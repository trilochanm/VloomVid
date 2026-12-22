import logging
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.models import VideoJobDB
from backend.database.repository import VideoJobRepository
from backend.models.video_job import JobStatus, VideoJob
from backend.services.credit_service import CreditService

logger = logging.getLogger(__name__)


class JobManager:
    """
    Database-backed manager for video-generation jobs.

    JobManager contains application/business logic.

    Database operations are delegated to VideoJobRepository.
    """

    def __init__(self, db: Session):
        """
        Initialize JobManager with a database session.
        """

        self.db = db
        self.repository = VideoJobRepository(db)

    # ---------------------------------------------------------
    # CREATE JOB
    # ---------------------------------------------------------

    def create_job(
        self,
        user_id: str,
        prompt: str,
        provider: str,
        model: str,
        duration_seconds: int,
        image_path: str | None = None,
    ) -> VideoJobDB:
        """
        Create a new video generation job
        owned by the authenticated user.
        """

        job_id = str(uuid4())

        return self.repository.create(
            job_id=job_id,
            user_id=user_id,
            prompt=prompt,
            provider=provider,
            model=model,
            duration_seconds=duration_seconds,
            status="queued",
            image_path=image_path,
        )

    def create_job_with_id(
        self,
        job_id: str,
        user_id: str,
        prompt: str,
        provider: str,
        model: str,
        duration_seconds: int,
        image_path: str | None = None,
        generation_settings: dict | None = None,
        estimated_cost_usd_micros: int | None = None,
        cost_status: str = "unavailable",
    ) -> VideoJobDB:
        """
        Create a video job using a caller-provided job ID.

        The repository only flushes. Transaction commit is handled
        by the database request boundary.
        """

        return self.repository.create(
            job_id=job_id,
            user_id=user_id,
            prompt=prompt,
            provider=provider,
            model=model,
            duration_seconds=duration_seconds,
            status="queued",
            image_path=image_path,
            generation_settings=generation_settings,
            estimated_cost_usd_micros=estimated_cost_usd_micros,
            cost_status=cost_status,
        )
    
    
    def get_job(self, job_id: str) -> VideoJobDB | None:
        """
        Retrieve a video-generation job by ID.
        """
        return self.repository.get_by_id(job_id)

        # ---------------------------------------------------------
    # GET JOB FOR USER
    # ---------------------------------------------------------

    def get_job_for_user(
        self,
        job_id: str,
        user_id: str,
    ) -> VideoJobDB | None:
        """
        Get a video job only if it belongs
        to the specified user.
        """

        return self.repository.get_for_user(
            job_id=job_id,
            user_id=user_id,
        )

    def list_jobs_for_user(
        self,
        user_id: str,
        limit: int = 20,
        offset: int = 0,
    ) -> list[VideoJobDB]:
        return self.repository.list_for_user(
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

    def count_jobs_for_user(
        self,
        user_id: str,
    ) -> int:
        return self.repository.count_for_user(user_id=user_id)
    
    # ---------------------------------------------------------
    # START JOB
    # ---------------------------------------------------------

    def start_job(
        self,
        job_id: str,
    ) -> VideoJob:

        job = self.repository.mark_processing(
            job_id
        )

        return self._to_domain(job)

    # ---------------------------------------------------------
    # COMPLETE JOB
    # ---------------------------------------------------------

    def complete_job(
        self,
        job_id: str,
        output_path: str,
        *,
        latency_ms: int | None = None,
    ) -> VideoJob:

        job = self.repository.mark_completed(
            job_id=job_id,
            output_path=output_path,
            latency_ms=latency_ms,
        )

        return self._to_domain(job)

    def set_provider_request_id(
        self,
        job_id: str,
        request_id: str,
    ) -> None:
        self.repository.set_provider_request_id(
            job_id,
            request_id,
        )

    def cancel_job(
        self,
        job_id: str,
        *,
        commit: bool = True,
    ) -> VideoJob:
        job = self.repository.mark_cancelled(job_id, commit=commit)
        return self._to_domain(job)

    # ---------------------------------------------------------
    # FAIL JOB
    # ---------------------------------------------------------

    def fail_job(
        self,
        job_id: str,
        error: str,
        *,
        commit: bool = True,
    ) -> VideoJob:

        job = self.repository.mark_failed(
            job_id=job_id,
            error=error,
            commit=commit,
        )

        return self._to_domain(job)

    # ---------------------------------------------------------
    # DELETE JOB
    # ---------------------------------------------------------

    def delete_job(
        self,
        job_id: str,
    ) -> bool:

        return self.repository.delete(
            job_id
        )

    # ---------------------------------------------------------
    # CONVERT DATABASE MODEL → DOMAIN MODEL
    # ---------------------------------------------------------

    def get_job_by_idempotency_key(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> VideoJobDB | None:
        return self.repository.get_by_idempotency_key(
            user_id=user_id,
            idempotency_key=idempotency_key,
        )

    def requeue_job(
        self,
        job_id: str,
    ) -> VideoJob:
        job = self.repository.requeue_job(job_id)
        return self._to_domain(job)

    def list_processing_jobs(
        self,
    ) -> list[VideoJobDB]:
        return self.repository.list_processing_jobs()

    def recover_stale_jobs(
        self,
        timeout_seconds: int | None = None,
    ) -> list[str]:
        """
        Recover orphaned or stale processing jobs.

        - If a job has NO provider_request_id (interrupted by worker crash/restart):
          Re-queue it back to 'queued' so it can be picked up and completed,
          provided it has not exceeded maximum recovery attempts.
        - If a job HAS provider_request_id and has exceeded timeout_seconds:
          Mark as failed with a timeout error and refund reserved credits.
        """
        if timeout_seconds is None:
            timeout_seconds = int(settings.VIDEO_GENERATION_TIMEOUT_SECONDS)

        now = datetime.now(timezone.utc)
        processing_jobs = self.repository.list_processing_jobs()
        recovered_job_ids = []
        credit_service = CreditService(self.db)

        for job in processing_jobs:
            job_started = job.started_at or job.created_at
            if job_started is not None:
                if job_started.tzinfo is None:
                    job_started = job_started.replace(tzinfo=timezone.utc)
                elapsed_seconds = (now - job_started).total_seconds()
            else:
                elapsed_seconds = 0.0

            if job.provider_request_id is None:
                gen_settings = dict(job.generation_settings or {})
                recovery_attempts = gen_settings.get("recovery_attempts", 0) + 1
                gen_settings["recovery_attempts"] = recovery_attempts

                if recovery_attempts > 3 or elapsed_seconds > timeout_seconds:
                    logger.warning(
                        "Failing job %s after %d recovery attempts / %.1fs elapsed",
                        job.id,
                        recovery_attempts,
                        elapsed_seconds,
                    )
                    self.fail_job(
                        job_id=job.id,
                        error="Generation timed out or exceeded recovery attempts following worker restart.",
                        commit=False,
                    )
                    credit_service.refund_failed_generation(job_id=job.id)
                    self.db.commit()
                else:
                    logger.info(
                        "Re-queuing interrupted job %s (attempt %d)",
                        job.id,
                        recovery_attempts,
                    )
                    job.generation_settings = gen_settings
                    self.repository.requeue_job(job.id)
                recovered_job_ids.append(job.id)
            else:
                if elapsed_seconds > timeout_seconds:
                    logger.warning(
                        "Timing out stale provider job %s after %.1fs",
                        job.id,
                        elapsed_seconds,
                    )
                    self.fail_job(
                        job_id=job.id,
                        error=f"Video generation timed out after exceeding {timeout_seconds} seconds.",
                        commit=False,
                    )
                    credit_service.refund_failed_generation(job_id=job.id)
                    self.db.commit()
                    recovered_job_ids.append(job.id)

        return recovered_job_ids

    def _to_domain(
        self,
        job: VideoJobDB,
    ) -> VideoJob:

        return VideoJob(
            id=job.id,
            prompt=job.prompt,
            provider=job.provider,
            model=job.model,
            duration_seconds=job.duration_seconds,
            image_path=job.image_path,
            status=JobStatus(job.status),
            output_path=job.output_path,
            error=job.error,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            generation_settings=job.generation_settings or {},
            estimated_cost_usd_micros=job.estimated_cost_usd_micros,
            actual_cost_usd_micros=job.actual_cost_usd_micros,
            cost_status=job.cost_status,
            provider_request_id=job.provider_request_id,
            latency_ms=job.latency_ms,
        )


    # ---------------------------------------------------------
    # GET NEXT QUEUED JOB
    # ---------------------------------------------------------

    def get_next_queued_job(
        self,
    ) -> VideoJob | None:

        job = self.repository.get_next_queued()

        if job is None:
            return None

        return self._to_domain(job)