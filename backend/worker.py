from contextlib import contextmanager
import logging
import time
from dataclasses import replace
from pathlib import Path
from typing import Iterator, Optional

from sqlalchemy.orm import Session

from backend.config import settings
from backend.models.video_job import (
    JobStatus,
    VideoJob,
)
from backend.providers.model import VideoModel
from backend.providers.registry import list_models
from backend.providers.exceptions import (
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.services.job_manager import JobManager
from backend.services.credit_service import CreditService
from backend.services.video_service import VideoService


logger = logging.getLogger(__name__)


def _model_for_job(provider: str, model_id: str, db: Session | None = None) -> VideoModel:
    provider_name = provider.strip().lower()
    model_identifier = model_id.strip().lower()

    for registered_model in list_models():
        if registered_model.provider.lower() != provider_name:
            continue

        if (
            registered_model.name.lower() == model_identifier
            or (
                registered_model.fal_model_id is not None
                and registered_model.fal_model_id.lower()
                == model_identifier
            )
            or (
                registered_model.fal_image_model_id is not None
                and registered_model.fal_image_model_id.lower()
                == model_identifier
            )
        ):
            if (
                registered_model.fal_image_model_id is not None
                and registered_model.fal_image_model_id.lower()
                == model_identifier
            ):
                return replace(
                    registered_model,
                    fal_model_id=registered_model.fal_image_model_id,
                )
            return registered_model

    if db is not None:
        try:
            from backend.database.models import ManagedVideoModelDB
            from sqlalchemy import select
            managed = db.scalar(
                select(ManagedVideoModelDB).where(
                    (ManagedVideoModelDB.id == model_identifier)
                    | (ManagedVideoModelDB.external_model_id == model_id)
                )
            )
            if managed is not None:
                return VideoModel(
                    name=managed.id,
                    provider=managed.provider_id,
                    fal_model_id=managed.external_model_id,
                    fal_image_model_id=managed.external_image_model_id,
                    supported_durations=tuple(managed.supported_durations or ()),
                    supported_resolutions=tuple(managed.supported_resolutions or ()),
                    supported_aspect_ratios=tuple(managed.supported_aspect_ratios or ()),
                    supports_text_to_video="text-to-video" in (managed.generation_modes or []),
                    supports_image_to_video="image-to-video" in (managed.generation_modes or []),
                    supports_audio=managed.supports_audio,
                    supports_dialogue=managed.supports_dialogue,
                    supports_reference_images=managed.supports_reference_images,
                    adapter_config=managed.adapter_config or {},
                    tags=tuple((managed.adapter_config or {}).get("tags", ())),
                )
        except Exception as exc:
            from sqlalchemy.exc import NoSuchTableError, OperationalError, ProgrammingError
            err_msg = str(exc).lower()
            is_managed_table_missing = (
                "managed_video_models" in err_msg
                and (
                    isinstance(exc, (NoSuchTableError, OperationalError, ProgrammingError))
                    or "no such table: managed_video_models" in err_msg
                )
                and any(pattern in err_msg for pattern in ("no such table", "does not exist", "doesn't exist"))
            )
            if is_managed_table_missing:
                try:
                    db.rollback()
                except Exception:
                    logger.exception(
                        "Failed to roll back session after missing managed_video_models table."
                    )
                logger.debug(
                    "Managed video models table not initialized while querying model '%s'; falling back to default resolution: %s",
                    model_id,
                    exc,
                )
            else:
                logger.error(
                    "Unexpected database error while querying managed model '%s': %s",
                    model_id,
                    exc,
                    exc_info=True,
                )
                raise

    return VideoModel(
        name=model_id,
        provider=provider,
        fal_model_id=(
            model_id
            if provider_name == "fal"
            else None
        ),
    )


class VideoWorker:
    """
    Production video-generation worker.

    Responsibilities:

    - Read jobs from the database
    - Process queued jobs
    - Move jobs to PROCESSING
    - Generate videos
    - Retry temporary provider failures
    - Mark successful jobs COMPLETED
    - Mark permanent failures FAILED

    Database session is injected into the worker.
    The caller owns the session lifecycle.
    """

    def __init__(
        self,
        db: Session | None = None,
        db_factory=None,
        video_service: Optional[VideoService] = None,
        max_retries: int = 2,
        retry_delay: float = 2.0,
    ):
        if db is None and db_factory is None:
            raise ValueError(
                "Database session is required."
            )

        if max_retries < 0:
            raise ValueError(
                "max_retries cannot be negative."
            )

        if retry_delay < 0:
            raise ValueError(
                "retry_delay cannot be negative."
            )

        self._owns_session = db_factory is not None
        self.db = db
        self.db_factory = db_factory

        self.job_manager = (
            JobManager(db) if (db is not None and not self._owns_session) else None
        )
        self.credit_service = (
            CreditService(db) if (db is not None and not self._owns_session) else None
        )

        self.video_service = (
            video_service
            if video_service is not None
            else VideoService()
        )

        self.max_retries = max_retries
        self.retry_delay = retry_delay

        logger.info(
            "VideoWorker initialized "
            "(max_retries=%s, retry_delay=%s, session_mode=%s)",
            self.max_retries,
            self.retry_delay,
            "factory" if self._owns_session else "injected",
        )

    @staticmethod
    def _safe_rollback(session: Session) -> None:
        try:
            session.rollback()
        except Exception:
            logger.exception("Failed to roll back database session.")

    @contextmanager
    def _session_scope(self) -> Iterator[Session]:
        """Yield a task-scoped SQLAlchemy session.

        - When ``db_factory`` is configured, opens a fresh session and closes it
          exactly once on exit.
        - When only a caller-injected ``db`` is configured, yields it without
          closing it (caller owns its lifecycle).
        - On any unhandled exception, rolls back safely without masking the
          original exception.
        """
        session = self.db_factory() if self._owns_session else self.db
        try:
            yield session
        except Exception:
            self._safe_rollback(session)
            raise
        finally:
            if self._owns_session:
                session.close()

    # =========================================================
    # PROCESS SPECIFIC JOB
    # =========================================================

    def process(
        self,
        job_id: str,
        *,
        already_claimed: bool = False,
    ) -> VideoJob:
        """
        Process one video-generation job.

        Database sessions are kept short-lived around state transitions and
        closed before external video generation begins. Temporary provider
        failures are retried; permanent failures move the job to FAILED and
        refund credits.
        """

        image_path_to_cleanup = None
        cleanup_image = False

        try:
            logger.info(
                "Processing video job: %s",
                job_id,
            )

            # Phase 1: Validate/start job and snapshot generation inputs in a
            # short-lived session before invoking any external provider.
            with self._session_scope() as db:
                job_manager = JobManager(db)
                credit_service = CreditService(db)
                job = job_manager.get_job(job_id)

                if job is None:
                    raise ValueError(
                        f"Video job not found: {job_id}"
                    )

                image_path_to_cleanup = job.image_path
                if job.status == JobStatus.CANCELLED:
                    credit_service.refund_failed_generation(job_id=job_id)
                    db.commit()
                    cleanup_image = True
                    return job_manager._to_domain(job)
                if job.status == JobStatus.COMPLETED:
                    cleanup_image = True
                    logger.info(
                        "Job already completed: %s",
                        job_id,
                    )
                    return job_manager._to_domain(job)

                if job.status == JobStatus.PROCESSING:
                    if not already_claimed:
                        logger.warning(
                            "Rejecting duplicate processing attempt for job %s",
                            job_id,
                        )
                        raise ValueError(
                            f"Video job is already being processed: {job_id}"
                        )
                    logger.info(
                        "Continuing processing for claimed job: %s",
                        job_id,
                    )
                elif job.status == JobStatus.QUEUED:
                    try:
                        job = job_manager.start_job(job_id)
                    except ValueError:
                        current_job = job_manager.get_job(job_id)
                        if (
                            current_job is not None
                            and current_job.status == JobStatus.CANCELLED.value
                        ):
                            credit_service.refund_failed_generation(job_id=job_id)
                            db.commit()
                            cleanup_image = True
                            return job_manager._to_domain(current_job)
                        raise
                else:
                    raise ValueError(
                        f"Video job cannot be processed "
                        f"from status {job.status}: "
                        f"{job_id}"
                    )

                video_model = _model_for_job(
                    provider=job.provider,
                    model_id=job.model,
                    db=db,
                )
                job_prompt = job.prompt
                job_duration_seconds = job.duration_seconds
                job_image_path = job.image_path
                job_generation_settings = (
                    dict(job.generation_settings)
                    if job.generation_settings
                    else None
                )

            # Phase 2: External video generation runs with NO open DB session.
            for attempt in range(self.max_retries + 1):
                should_retry = False
                retry_sleep = 0.0

                try:
                    attempt_started = time.monotonic()
                    logger.info(
                        "Generating video "
                        "(job=%s, attempt=%s/%s)",
                        job_id,
                        attempt + 1,
                        self.max_retries + 1,
                    )

                    provider_settings = (
                        dict(job_generation_settings)
                        if job_generation_settings
                        else {}
                    )
                    brand_logo_id = provider_settings.pop("brand_logo_id", None)
                    brand_logo_position = provider_settings.pop(
                        "brand_logo_position", "top-right"
                    )

                    generation_arguments = {
                        "prompt": job_prompt,
                        "model": video_model,
                        "duration_seconds": job_duration_seconds,
                    }
                    if job_image_path is not None:
                        generation_arguments["image_path"] = job_image_path
                    if provider_settings:
                        generation_arguments["generation_settings"] = (
                            provider_settings
                        )

                    if isinstance(self.video_service, VideoService):
                        def persist_provider_request(request_id: str) -> None:
                            with self._session_scope() as req_db:
                                JobManager(req_db).set_provider_request_id(
                                    job_id,
                                    request_id,
                                )

                        output_path = self.video_service.generate(
                            **generation_arguments,
                            on_provider_request=persist_provider_request,
                            allow_fallback=False,
                        )
                    else:
                        generation_arguments.pop("generation_settings", None)
                        output_path = self.video_service.generate(
                            **generation_arguments
                        )

                    if brand_logo_id:
                        from backend.services.logo_overlay_service import (
                            LogoOverlayService,
                            resolve_brand_logo_path,
                        )

                        logo_path = resolve_brand_logo_path(brand_logo_id)
                        output_path = LogoOverlayService().apply_logo(
                            output_path,
                            logo_path,
                            position=brand_logo_position,
                        )

                    # Phase 3A: Persist completion in a fresh short-lived session,
                    # guarding against mid-flight user cancellation.
                    cancelled_domain_job = None
                    with self._session_scope() as complete_db:
                        complete_mgr = JobManager(complete_db)
                        current_before_complete = complete_mgr.get_job(job_id)
                        if (
                            current_before_complete is not None
                            and current_before_complete.status
                            == JobStatus.CANCELLED.value
                        ):
                            CreditService(complete_db).refund_failed_generation(
                                job_id=job_id
                            )
                            complete_db.commit()
                            cancelled_domain_job = complete_mgr._to_domain(
                                current_before_complete
                            )
                        else:
                            try:
                                completed_job = complete_mgr.complete_job(
                                    job_id=job_id,
                                    output_path=output_path,
                                    latency_ms=int(
                                        (time.monotonic() - attempt_started)
                                        * 1000
                                    ),
                                )
                            except ValueError:
                                latest = complete_mgr.get_job(job_id)
                                if (
                                    latest is not None
                                    and latest.status
                                    == JobStatus.CANCELLED.value
                                ):
                                    CreditService(
                                        complete_db
                                    ).refund_failed_generation(job_id=job_id)
                                    complete_db.commit()
                                    cancelled_domain_job = (
                                        complete_mgr._to_domain(latest)
                                    )
                                else:
                                    raise

                    cleanup_image = True
                    if cancelled_domain_job is not None:
                        self._remove_cancelled_output(output_path)
                        logger.info(
                            "Video job %s was cancelled before completion; discarded output.",
                            job_id,
                        )
                        return cancelled_domain_job

                    logger.info(
                        "Video job completed: %s",
                        job_id,
                    )

                    return completed_job

                except Exception as error:
                    # Phase 3B: Inspect state and record failure/refund in a
                    # clean, fresh session (any prior session was rolled back
                    # and closed by _session_scope).
                    with self._session_scope() as err_db:
                        err_job_manager = JobManager(err_db)
                        err_credit_service = CreditService(err_db)
                        current_job = err_job_manager.get_job(job_id)
                        if (
                            current_job is not None
                            and current_job.status == JobStatus.CANCELLED.value
                        ):
                            err_credit_service.refund_failed_generation(
                                job_id=job_id
                            )
                            err_db.commit()
                            cleanup_image = True
                            return err_job_manager._to_domain(current_job)

                        provider_already_accepted = (
                            current_job is not None
                            and current_job.provider in ("fal", "heygen")
                            and current_job.provider_request_id is not None
                        )
                        retryable = (
                            self._is_retryable_error(error)
                            and not provider_already_accepted
                        )
                        is_last_attempt = attempt >= self.max_retries

                        if retryable and not is_last_attempt:
                            should_retry = True
                            retry_sleep = self.retry_delay * (2 ** attempt)
                            logger.warning(
                                "Retryable video error "
                                "(job=%s, attempt=%s). "
                                "Retrying in %.1f seconds: %s",
                                job_id,
                                attempt + 1,
                                retry_sleep,
                                error,
                            )
                        else:
                            logger.error(
                                "Video job failed "
                                "(job=%s, attempts=%s): %s",
                                job_id,
                                attempt + 1,
                                error,
                                exc_info=True,
                            )

                            failed_job = err_job_manager.fail_job(
                                job_id=job_id,
                                error=str(error),
                                commit=False,
                            )

                            err_credit_service.refund_failed_generation(
                                job_id=job_id
                            )
                            err_db.commit()
                            cleanup_image = True

                            return failed_job

                if should_retry:
                    if retry_sleep > 0:
                        time.sleep(retry_sleep)
                    continue

            raise RuntimeError(
                "Video worker exited unexpectedly "
                f"for job: {job_id}"
            )
        finally:
            if (
                cleanup_image
                and image_path_to_cleanup is not None
            ):
                self._remove_source_image(image_path_to_cleanup)

    @staticmethod
    def _remove_source_image(image_path: str) -> None:
        upload_root = (Path(settings.OUTPUT_DIR) / "uploads").resolve()
        image = Path(image_path).resolve()
        try:
            image.relative_to(upload_root)
        except ValueError:
            logger.error(
                "Refusing to remove image outside upload directory: %s",
                image_path,
            )
            return

        try:
            image.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Could not remove uploaded source image: %s",
                image_path,
            )

    @staticmethod
    def _remove_cancelled_output(output_path: str | None) -> None:
        if not output_path:
            return
        output_root = Path(settings.OUTPUT_DIR).resolve()
        candidate = Path(output_path)
        if not candidate.is_absolute():
            configured_parts = tuple(
                p for p in Path(settings.OUTPUT_DIR).parts if p not in (".", "")
            )
            if (
                configured_parts
                and candidate.parts[: len(configured_parts)] == configured_parts
            ):
                candidate = Path(*candidate.parts[len(configured_parts) :])
            elif candidate.parts and candidate.parts[0] == output_root.name:
                candidate = Path(*candidate.parts[1:])
            candidate = output_root / candidate
        resolved = candidate.resolve(strict=False)
        try:
            resolved.relative_to(output_root)
        except ValueError:
            logger.error(
                "Refusing to remove cancelled output outside output directory: %s",
                output_path,
            )
            return
        try:
            if resolved.is_file():
                resolved.unlink(missing_ok=True)
        except OSError:
            logger.exception(
                "Could not remove cancelled job output: %s",
                output_path,
            )

    # =========================================================
    # PROCESS NEXT QUEUED JOB
    # =========================================================

    def process_next(
        self,
    ) -> Optional[VideoJob]:
        """
        Find and process the oldest queued job.

        Returns:
            VideoJob if a job was processed.
            None if no queued job exists.
        """

        with self._session_scope() as session:
            job_manager = JobManager(session)
            job = job_manager.repository.claim_next_queued_job()

            if job is None:
                logger.info(
                    "No queued video jobs found."
                )
                return None

            claimed_job_id = job.id
            logger.info(
                "Claimed queued job: %s",
                claimed_job_id,
            )

        return self.process(claimed_job_id, already_claimed=True)

    # =========================================================
    # RUN ONCE
    # =========================================================

    def run_once(
        self,
        job_id: str,
    ) -> VideoJob:
        """
        Process one specific video job.
        """

        return self.process(
            job_id
        )

    def recover_stale_jobs(
        self,
        timeout_seconds: int | None = None,
    ) -> list[str]:
        """
        Scan and recover orphaned or stuck processing jobs.
        """
        with self._session_scope() as db:
            manager = JobManager(db)
            return manager.recover_stale_jobs(timeout_seconds=timeout_seconds)

    def process_due_subscriptions(
        self,
        *,
        batch_size: int = 100,
    ) -> dict[str, int]:
        """
        Run one subscription lifecycle sweep (period-end expiry and monthly
        credit releases for multi-month subscriptions) in an isolated session.
        """
        from backend.services.subscription_service import SubscriptionService

        with self._session_scope() as db:
            service = SubscriptionService(db)
            return service.process_due_subscriptions(batch_size=batch_size)

    # =========================================================
    # RETRY CLASSIFICATION
    # =========================================================

    @staticmethod
    def _is_retryable_error(
        error: Exception,
    ) -> bool:
        """
        Determine whether a provider error
        should be retried.
        """

        # -----------------------------------------------------
        # Temporary provider failures
        # -----------------------------------------------------

        if isinstance(
            error,
            (
                VideoProviderTimeoutError,
                VideoProviderUnavailableError,
                ConnectionError,
                TimeoutError,
            ),
        ):
            return True

        # -----------------------------------------------------
        # Quota errors should NOT be retried
        # -----------------------------------------------------

        if isinstance(
            error,
            VideoProviderQuotaError,
        ):
            return False

        # Transient socket/network errors
        error_name = type(error).__name__.lower()
        if any(term in error_name for term in ("timeout", "connect", "connection")):
            return True

        return False