import asyncio
import json
import logging
from pathlib import Path
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from backend.api.errors import VideoConcurrencyLimitExceeded
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.models import UserDB, VideoJobDB
from backend.api.schemas import (
    BrandLogoUploadResponse,
    CustomerConcurrencyResponse,
    CustomerVideoCreateResponse,
    CustomerVideoModelOptionResponse,
    CustomerVideoOptionsResponse,
    CustomerVideoStatusResponse,
    VideoCreateRequest,
    VideoCreateResponse,
    VideoModelOptionResponse,
    VideoOptionsResponse,
    VideoStatusResponse,
)
from backend.database.connection import get_db
from backend.providers.fal import FalVideoProvider
from backend.services.credit_service import CreditService
from backend.services.logo_overlay_service import (
    get_logo_upload_dir,
    normalize_logo_position,
    resolve_brand_logo_path,
)
from backend.services.video_creation_service import VideoCreationService
from backend.services.job_manager import JobManager
from backend.services.model_management_service import ModelManagementService
from backend.services.pricing_service import PricingService
from backend.services.video_catalog import (
    DISABLED_VIDEO_OPTIONS,
    PublicVideoOption,
    VIDEO_OPTIONS,
    get_catalog_video_options,
    get_disabled_video_options,
)

logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_SIGNATURES = (
    ("image/jpeg", ".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    ("image/png", ".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    ("image/webp", ".webp", lambda data: (
        data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    )),
)
router = APIRouter(
    prefix="/api/v1/videos",
    tags=["videos"],
)


@router.get(
    "/options",
    response_model=CustomerVideoOptionsResponse,
)
def get_video_options(
    db: Session = Depends(get_db),
    generation_mode: str | None = None,
    mode: str | None = None,
    duration_seconds: int | None = Query(default=None, ge=1, le=60),
    resolution: str | None = None,
    aspect_ratio: str | None = None,
    generate_audio: bool | None = None,
):
    pricing_service = PricingService(db)
    credit_service = CreditService(db)
    model_service = ModelManagementService(db)
    models = []
    unavailable_models = []

    target_mode = (generation_mode or mode or "").strip().lower() or None
    effective_options = model_service.get_effective_models(include_disabled=True)

    for option in effective_options:
        if target_mode and option.mode.lower() != target_mode:
            continue
        if not option.enabled:
            unavailable_models.append(
                f"{option.name} ({option.mode}): {option.unavailable_reason or 'The selected model is disabled.'}"
            )
            continue
        if (
            option.provider == "fal"
            and not settings.FAL_KEY
            and settings.VIDEO_PROVIDER.lower() != "mock"
        ):
            unavailable_models.append(
                f"{option.name} ({option.mode}): FAL_KEY is not configured."
            )
            continue
        if (
            option.provider == "heygen"
            and not settings.HEYGEN_API_KEY
            and settings.VIDEO_PROVIDER.lower() != "mock"
        ):
            unavailable_models.append(
                f"{option.name} ({option.mode}): HEYGEN_API_KEY is not configured."
            )
            continue
        if (
            option.provider == "huggingface"
            and not settings.HF_TOKEN
            and settings.VIDEO_PROVIDER.lower() != "mock"
        ):
            unavailable_models.append(
                f"{option.name} ({option.mode}): HF_TOKEN is not configured."
            )
            continue
        estimates = {}
        costs = {}
        # Resolve candidate-specific resolution without cross-model constraint poisoning
        req_res = resolution.strip() if resolution and resolution.strip() else None
        if req_res and req_res in option.supported_resolutions:
            candidate_resolution = req_res
        elif "720p" in option.supported_resolutions:
            candidate_resolution = "720p"
        elif option.supported_resolutions:
            candidate_resolution = option.supported_resolutions[0]
        else:
            candidate_resolution = None

        # Resolve candidate-specific aspect ratio without cross-model constraint poisoning
        req_aspect = aspect_ratio.strip() if aspect_ratio and aspect_ratio.strip() else None
        if req_aspect and req_aspect in option.supported_aspect_ratios:
            candidate_aspect_ratio = req_aspect
        elif "16:9" in option.supported_aspect_ratios:
            candidate_aspect_ratio = "16:9"
        elif option.supported_aspect_ratios:
            candidate_aspect_ratio = option.supported_aspect_ratios[0]
        else:
            candidate_aspect_ratio = None

        # Resolve candidate-specific audio setting
        if generate_audio is not None and option.supports_audio:
            candidate_audio = generate_audio
        else:
            candidate_audio = option.supports_audio

        try:
            pricing = pricing_service.get_pricing(
                provider=option.provider,
                model=option.model,
                generation_mode=option.mode,
            )
            for duration in option.durations_seconds:
                _, provider_cost, customer_value, _ = pricing_service.estimate_request(
                    provider=option.provider,
                    model=option.model,
                    generation_mode=option.mode,
                    duration_seconds=duration,
                    resolution=candidate_resolution,
                    aspect_ratio=candidate_aspect_ratio,
                    generate_audio=candidate_audio,
                )
                estimates[str(duration)] = float(
                    Decimal(
                        credit_service.dollars_to_microcredits(customer_value)
                    )
                    / Decimal("100")
                )
                costs[str(duration)] = provider_cost
        except ValueError as error:
            logger.warning(
                "Video model is unavailable: %s/%s",
                option.provider,
                option.model,
            )
            unavailable_models.append(f"{option.name} ({option.mode}): {error}")
            continue

        estimate_duration = (
            duration_seconds
            if duration_seconds in option.durations_seconds
            else option.durations_seconds[0]
        )
        estimated_cost = costs[str(estimate_duration)]
        models.append(
            VideoModelOptionResponse(
                mode=option.mode,
                provider=option.provider,
                model=option.model,
                name=option.name,
                durations_seconds=list(option.durations_seconds),
                estimated_credits_by_duration=estimates,
                estimated_cost_usd_by_duration=costs,
                supported_resolutions=list(option.supported_resolutions),
                supported_aspect_ratios=list(option.supported_aspect_ratios),
                supports_audio=option.supports_audio,
                pricing_source=pricing.source,
                within_job_budget=(
                    estimated_cost
                    <= Decimal(str(settings.VIDEO_MAX_JOB_COST_USD))
                ),
            )
        )
    def _model_sort_key(m: VideoModelOptionResponse):
        target_dur = str(duration_seconds) if duration_seconds is not None else None
        if target_dur and target_dur in m.estimated_credits_by_duration:
            credit_cost = m.estimated_credits_by_duration[target_dur]
        elif m.durations_seconds and str(m.durations_seconds[0]) in m.estimated_credits_by_duration:
            credit_cost = m.estimated_credits_by_duration[str(m.durations_seconds[0])]
        else:
            credit_cost = float("inf")
        return (credit_cost, m.name.lower(), m.model.lower())

    models.sort(key=_model_sort_key)

    customer_models = [
        CustomerVideoModelOptionResponse(
            mode=m.mode,
            provider=m.provider,
            model=m.model,
            name=m.name,
            durations_seconds=m.durations_seconds,
            estimated_credits_by_duration=m.estimated_credits_by_duration,
            supported_resolutions=m.supported_resolutions,
            supported_aspect_ratios=m.supported_aspect_ratios,
            supports_audio=m.supports_audio,
            within_job_budget=m.within_job_budget,
        )
        for m in models
    ]

    return CustomerVideoOptionsResponse(
        models=customer_models,
        unavailable_models=unavailable_models,
    )


def _resolve_video_option(
    *,
    provider: str,
    model: str,
    mode: str,
    duration_seconds: int,
    resolution: str | None,
    aspect_ratio: str | None,
    generate_audio: bool | None,
    db: Session | None = None,
) -> tuple[dict[str, object], PublicVideoOption]:
    if db is not None:
        model_service = ModelManagementService(db)
        effective_options = model_service.get_effective_models(include_disabled=True)
    else:
        effective_options = list(VIDEO_OPTIONS) + list(DISABLED_VIDEO_OPTIONS)

    clean_provider = provider.strip().lower()
    clean_model = model.strip().lower()

    option = next(
        (
            item
            for item in effective_options
            if item.provider.lower() == clean_provider
            and (
                item.model.lower() == clean_model
                or item.name.lower() == clean_model
            )
            and item.mode == mode
        ),
        None,
    )
    if option is None:
        raise ValueError("The selected model and generation mode are unavailable.")
    if not option.enabled:
        raise ValueError(
            option.unavailable_reason or "The selected model is disabled."
        )
    if (
        option.provider == "fal"
        and not settings.FAL_KEY
        and settings.VIDEO_PROVIDER.lower() != "mock"
    ):
        raise ValueError("FAL_KEY is not configured.")
    if (
        option.provider == "heygen"
        and not settings.HEYGEN_API_KEY
        and settings.VIDEO_PROVIDER.lower() != "mock"
    ):
        raise ValueError("HEYGEN_API_KEY is not configured.")
    if (
        option.provider == "huggingface"
        and not settings.HF_TOKEN
        and settings.VIDEO_PROVIDER.lower() != "mock"
    ):
        raise ValueError("HF_TOKEN is not configured.")
    if duration_seconds not in option.durations_seconds:
        raise ValueError("The selected duration is unavailable for this model.")

    settings_for_generation: dict[str, object] = {}
    if option.supported_resolutions:
        if resolution not in option.supported_resolutions:
            raise ValueError("Select a supported video resolution.")
        settings_for_generation["resolution"] = resolution
    elif resolution is not None:
        raise ValueError("This model does not accept a resolution option.")

    if option.supported_aspect_ratios:
        if aspect_ratio not in option.supported_aspect_ratios:
            raise ValueError("Select a supported aspect ratio.")
        settings_for_generation["aspect_ratio"] = aspect_ratio
    elif aspect_ratio is not None:
        raise ValueError("This model does not accept an aspect-ratio option.")

    if option.supports_audio:
        if generate_audio is None:
            raise ValueError("Select whether generated audio is enabled.")
        settings_for_generation["generate_audio"] = generate_audio
    elif generate_audio:
        raise ValueError("This model does not support an audio option.")

    return settings_for_generation, option


async def _save_image_upload(image: UploadFile, *, target_dir: Path | None = None) -> str:
    content = await image.read(MAX_IMAGE_BYTES + 1)
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Image must be 10 MB or smaller.",
        )

    image_signature = next(
        (
            signature
            for signature in IMAGE_SIGNATURES
            if signature[2](content)
        ),
        None,
    )
    if image_signature is None or image.content_type != image_signature[0]:
        raise HTTPException(
            status_code=415,
            detail="Upload a valid JPEG, PNG, or WebP image.",
        )

    upload_directory = target_dir or (Path(settings.OUTPUT_DIR) / "uploads")
    upload_directory.mkdir(parents=True, exist_ok=True)
    image_path = upload_directory / f"{uuid4().hex}{image_signature[1]}"
    image_path.write_bytes(content)
    return str(image_path.resolve())


@router.post(
    "/logo",
    response_model=BrandLogoUploadResponse,
)
async def upload_brand_logo(
    logo: UploadFile = File(...),
    current_user: UserDB = Depends(get_current_user),
):
    """Upload a brand logo (PNG/JPEG/WebP) to composite onto generated videos."""
    del current_user
    saved_path = Path(await _save_image_upload(logo, target_dir=get_logo_upload_dir()))
    return BrandLogoUploadResponse(logo_id=saved_path.name)


def _resolve_job_output_file(output_path: str | None) -> Path:
    """
    Resolve a stored video output path relative to the app output root.

    This prevents path traversal and ensures the job can only serve files
    inside the configured application output directory.
    """

    if not output_path:
        raise ValueError("Video output path is not available.")

    output_root = Path(settings.OUTPUT_DIR).resolve()
    candidate = Path(output_path)

    if candidate.is_absolute():
        resolved = candidate.resolve(strict=False)
    else:
        configured_parts = tuple(
            p for p in Path(settings.OUTPUT_DIR).parts if p not in (".", "")
        )
        if configured_parts and candidate.parts[: len(configured_parts)] == configured_parts:
            candidate = Path(*candidate.parts[len(configured_parts) :])
        elif candidate.parts and candidate.parts[0] == output_root.name:
            candidate = Path(*candidate.parts[1:])

        resolved = (output_root / candidate).resolve(strict=False)

    try:
        resolved.relative_to(output_root)
    except ValueError as exc:
        raise ValueError(
            "Video output path is outside the configured output directory."
        ) from exc

    if not resolved.is_file():
        raise FileNotFoundError(f"Video output file not found: {resolved}")

    return resolved


def _remove_uploaded_image(image_path: str | None) -> None:
    if image_path is None:
        return
    upload_root = (Path(settings.OUTPUT_DIR) / "uploads").resolve()
    candidate = Path(image_path).resolve()
    try:
        candidate.relative_to(upload_root)
    except ValueError:
        logger.error("Refusing to remove image outside upload directory.")
        return
    try:
        candidate.unlink(missing_ok=True)
    except OSError:
        logger.exception("Could not remove cancelled job's uploaded image.")


@router.post(
    "",
    response_model=CustomerVideoCreateResponse,
)

def create_video(
    request: VideoCreateRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    effective_idempotency_key = (
        idempotency_key or x_idempotency_key or request.idempotency_key or ""
    ).strip() or None
    """
    Create a new video-generation job
    owned by the authenticated user.
    """

    try:
        generation_settings, selected_option = _resolve_video_option(
            provider=request.provider,
            model=request.model,
            mode="text-to-video",
            duration_seconds=request.duration_seconds,
            resolution=request.resolution,
            aspect_ratio=request.aspect_ratio,
            generate_audio=request.generate_audio,
            db=db,
        )
        if request.brand_logo_id:
            resolve_brand_logo_path(request.brand_logo_id)
            generation_settings["brand_logo_id"] = request.brand_logo_id.strip()
            generation_settings["brand_logo_position"] = normalize_logo_position(
                request.brand_logo_position
            )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    service = VideoCreationService(db)

    try:
        job, customer_value, charged_microcredits = (
            service.create_video_job(
                user_id=current_user.id,
                prompt=request.prompt,
                provider=selected_option.provider,
                model=selected_option.model,
                duration_seconds=request.duration_seconds,
                generation_mode=selected_option.mode,
                generation_settings=generation_settings,
                idempotency_key=effective_idempotency_key,
            )
        )

    except VideoConcurrencyLimitExceeded as error:
        raise HTTPException(
            status_code=429,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error),
        ) from error

    return CustomerVideoCreateResponse(
            job_id=job.id,
            status=job.status,
            provider=job.provider,
            model=job.model,
            charged_credits=float(
                Decimal(charged_microcredits) / Decimal("100")
            ),
        )


@router.post(
    "/image-to-video",
    response_model=CustomerVideoCreateResponse,
)
async def create_image_to_video(
    prompt: str = Form(..., min_length=1, max_length=5000),
    provider: str = Form(..., min_length=1, max_length=100),
    model: str = Form(..., min_length=1, max_length=200),
    duration_seconds: int = Form(..., gt=0, le=60),
    resolution: str | None = Form(default=None),
    aspect_ratio: str | None = Form(default=None),
    generate_audio: bool | None = Form(default=None),
    brand_logo_id: str | None = Form(default=None),
    brand_logo_position: str | None = Form(default=None),
    idempotency_key_form: str | None = Form(default=None, alias="idempotency_key"),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    effective_idempotency_key = (
        idempotency_key or x_idempotency_key or idempotency_key_form or ""
    ).strip() or None
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(
            status_code=422,
            detail="Prompt must not be blank.",
        )

    try:
        generation_settings, selected_option = _resolve_video_option(
            provider=provider,
            model=model,
            mode="image-to-video",
            duration_seconds=duration_seconds,
            resolution=resolution,
            aspect_ratio=aspect_ratio,
            generate_audio=generate_audio,
            db=db,
        )
        if brand_logo_id:
            resolve_brand_logo_path(brand_logo_id)
            generation_settings["brand_logo_id"] = brand_logo_id.strip()
            generation_settings["brand_logo_position"] = normalize_logo_position(
                brand_logo_position
            )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    image_path = await _save_image_upload(image)
    keep_image = False
    try:
        service = VideoCreationService(db)
        try:
            job, customer_value, charged_microcredits = (
                service.create_video_job(
                    user_id=current_user.id,
                    prompt=prompt,
                    provider=selected_option.provider,
                    model=selected_option.model,
                    duration_seconds=duration_seconds,
                    image_path=image_path,
                    generation_mode=selected_option.mode,
                    generation_settings=generation_settings,
                    idempotency_key=effective_idempotency_key,
                )
            )
        except VideoConcurrencyLimitExceeded as error:
            raise HTTPException(
                status_code=429,
                detail=str(error),
            ) from error
        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail=str(error),
            ) from error

        if job.image_path == image_path:
            keep_image = True
        return CustomerVideoCreateResponse(
            job_id=job.id,
            status=job.status,
            provider=job.provider,
            model=job.model,
            charged_credits=float(
                Decimal(charged_microcredits) / Decimal("100")
            ),
        )
    finally:
        if not keep_image:
            Path(image_path).unlink(missing_ok=True)


@router.get(
    "/{job_id}/download",
)
def download_video(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Download the MP4 for a completed job owned by the authenticated user.
    """

    manager = JobManager(db)

    job = manager.get_job_for_user(
        job_id=job_id,
        user_id=current_user.id,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail=f"Video job not found: {job_id}",
        )

    if job.status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Video job is not completed.",
        )

    try:
        resolved_path = _resolve_job_output_file(job.output_path)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail="Video output file not found.",
        ) from exc

    return FileResponse(
        path=str(resolved_path),
        media_type="video/mp4",
        filename=resolved_path.name,
    )


@router.post(
    "/{job_id}/cancel",
    response_model=CustomerVideoStatusResponse,
)
def cancel_video(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    manager = JobManager(db)
    job = manager.get_job_for_user(job_id=job_id, user_id=current_user.id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail=f"Video job not found: {job_id}",
        )
    if job.status not in ("queued", "processing"):
        raise HTTPException(
            status_code=409,
            detail=f"Video job cannot be cancelled from status {job.status}.",
        )
    was_queued = job.status == "queued"
    uploaded_image_path = job.image_path
    if job.status == "processing":
        is_mock_job = (
            job.provider in ("mock", "mock-provider")
            or (
                settings.VIDEO_PROVIDER.lower() == "mock"
                and not job.provider_request_id
            )
        )
        if not is_mock_job:
            if job.provider != "fal" or not job.provider_request_id:
                raise HTTPException(
                    status_code=409,
                    detail="The active provider request cannot be safely cancelled.",
                )
            try:
                FalVideoProvider.cancel_request(
                    model_id=job.model,
                    request_id=job.provider_request_id,
                )
            except Exception as error:
                logger.warning(
                    "Provider cancellation failed for video job %s.",
                    job_id,
                    exc_info=True,
                )
                raise HTTPException(
                    status_code=502,
                    detail="The provider could not cancel this generation.",
                ) from error

    try:
        manager.cancel_job(job_id, commit=False)
        CreditService(db).refund_failed_generation(job_id=job_id)
        db.commit()
    except ValueError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception:
        db.rollback()
        raise

    if was_queued:
        _remove_uploaded_image(uploaded_image_path)

    cancelled = manager.get_job_for_user(
        job_id=job_id,
        user_id=current_user.id,
    )
    if cancelled is None:
        raise HTTPException(status_code=404, detail="Video job not found.")
    return CustomerVideoStatusResponse(
        job_id=cancelled.id,
        status=cancelled.status,
        prompt=cancelled.prompt,
        provider=cancelled.provider,
        model=cancelled.model,
        output_path=cancelled.output_path,
        error=cancelled.error,
        latency_ms=cancelled.latency_ms,
        generation_settings=cancelled.generation_settings or {},
        created_at=cancelled.created_at,
        started_at=cancelled.started_at,
        completed_at=cancelled.completed_at,
    )


@router.get(
    "/{job_id}/events",
)
async def stream_video_events(
    job_id: str,
    request: Request,
    poll_interval_ms: int = Query(default=1500, ge=100, le=10000),
    max_events: int = Query(default=60, ge=1, le=300),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Stream live customer-safe Server-Sent Events (SSE) for a video job owned
    by the authenticated user. Closes automatically on terminal status.
    """
    manager = JobManager(db)
    initial_job = manager.get_job_for_user(
        job_id=job_id,
        user_id=current_user.id,
    )
    if initial_job is None:
        raise HTTPException(
            status_code=404,
            detail=f"Video job not found: {job_id}",
        )

    user_id = current_user.id

    def _serialize_job(row: VideoJobDB) -> str:
        dto = CustomerVideoStatusResponse(
            job_id=row.id,
            status=row.status,
            prompt=row.prompt,
            provider=row.provider,
            model=row.model,
            output_path=row.output_path,
            error=row.error,
            latency_ms=row.latency_ms,
            generation_settings=row.generation_settings or {},
            created_at=row.created_at,
            started_at=row.started_at,
            completed_at=row.completed_at,
        )
        return json.dumps(dto.model_dump(mode="json"))

    async def event_generator():
        emitted = 0
        last_payload: str | None = None

        while emitted < max_events:
            if emitted > 0:
                if await request.is_disconnected():
                    break
                await asyncio.sleep(poll_interval_ms / 1000.0)
                db.rollback()

            current = JobManager(db).get_job_for_user(
                job_id=job_id,
                user_id=user_id,
            )
            if current is None:
                break

            payload = _serialize_job(current)
            if payload != last_payload:
                yield f"event: status\ndata: {payload}\n\n"
                last_payload = payload
                emitted += 1
            else:
                yield ": keepalive\n\n"
                emitted += 1

            if current.status in ("completed", "failed", "cancelled"):
                break

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/concurrency",
    response_model=CustomerConcurrencyResponse,
)
def get_concurrency_status(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Return the authenticated customer's effective concurrency limit and current active job count.
    Exposes only safe concurrency metrics; never exposes internal provider or cost details.
    """
    service = VideoCreationService(db)
    concurrency_limit = service.get_effective_concurrency_limit(current_user.id)
    active_jobs = service.get_active_job_count(current_user.id)
    return CustomerConcurrencyResponse(
        concurrency_limit=concurrency_limit,
        active_jobs=active_jobs,
    )


@router.get(
    "/{job_id}",
    response_model=CustomerVideoStatusResponse,
)
def get_video_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(
        get_current_user
    ),
):
    """
    Return the current status of a video job
    owned by the authenticated user.
    """

    manager = JobManager(db)

    job = manager.get_job_for_user(
        job_id=job_id,
        user_id=current_user.id,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail=f"Video job not found: {job_id}",
        )

    return CustomerVideoStatusResponse(
        job_id=job.id,
        status=job.status,
        prompt=job.prompt,
        provider=job.provider,
        model=job.model,
        output_path=job.output_path,
        error=job.error,
        latency_ms=job.latency_ms,
        generation_settings=job.generation_settings or {},
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )

@router.get(
    "",
    response_model=list[CustomerVideoStatusResponse],
)
def list_my_videos(
    response: Response,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """
    List video jobs owned by the authenticated user with validated pagination.
    Strict current_user.id filtering is enforced.
    Returns customer-safe video status DTOs only.
    """
    manager = JobManager(db)
    jobs = manager.list_jobs_for_user(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    total_count = manager.count_jobs_for_user(user_id=current_user.id)
    response.headers["X-Total-Count"] = str(total_count)

    return [
        CustomerVideoStatusResponse(
            job_id=job.id,
            status=job.status,
            prompt=job.prompt,
            provider=job.provider,
            model=job.model,
            output_path=job.output_path,
            error=job.error,
            latency_ms=job.latency_ms,
            generation_settings=job.generation_settings or {},
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )
        for job in jobs
    ]
