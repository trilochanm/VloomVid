from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.api.image_schemas import (
    ImageCreateRequest,
    ImageJobListResponse,
    ImageJobResponse,
    ImageModelOptionResponse,
    ImageOptionsResponse,
)
from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import ImageJobDB, UserDB
from backend.providers.exceptions import VideoProviderError
from backend.services.image_generation_service import (
    ImageGenerationService,
    get_image_output_dir,
)

router = APIRouter(
    prefix="/api/v1/images",
    tags=["images"],
)


def _serialize_job(job: ImageJobDB) -> ImageJobResponse:
    image_urls = [
        f"/api/v1/images/{job.id}/files/{idx}"
        for idx in range(len(job.output_paths or []))
    ]
    return ImageJobResponse(
        job_id=job.id,
        status=job.status,
        provider=job.provider,
        model=job.model,
        prompt=job.prompt,
        aspect_ratio=job.aspect_ratio,
        quality_tier=job.quality_tier,
        num_images=job.num_images,
        width=job.width,
        height=job.height,
        charged_credits=ImageGenerationService.charged_credits_from_micros(
            job.charged_credits_micros
        ),
        image_urls=image_urls,
        latency_ms=job.latency_ms,
        error=job.error,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


@router.get("/options", response_model=ImageOptionsResponse)
def get_image_options(
    db: Session = Depends(get_db),
    aspect_ratio: str = Query(default="1:1"),
    num_images: int = Query(default=1, ge=1, le=4),
):
    service = ImageGenerationService(db)
    models, unavailable = service.list_options(
        aspect_ratio=aspect_ratio,
        num_images=num_images,
    )
    return ImageOptionsResponse(
        models=[ImageModelOptionResponse(**item) for item in models],
        unavailable_models=unavailable,
    )


@router.post("", response_model=ImageJobResponse)
def create_image(
    payload: ImageCreateRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    service = ImageGenerationService(db)
    resolved_idem = idempotency_key or x_idempotency_key
    try:
        job = service.generate_image(
            user_id=current_user.id,
            prompt=payload.prompt,
            model=payload.model,
            aspect_ratio=payload.aspect_ratio,
            quality_tier=payload.quality_tier,
            num_images=payload.num_images,
            negative_prompt=payload.negative_prompt,
            idempotency_key=resolved_idem,
        )
        return _serialize_job(job)
    except ValueError as exc:
        detail = str(exc)
        status_code = 400
        raise HTTPException(status_code=status_code, detail=detail) from exc
    except VideoProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail="Image generation failed with the upstream provider. Your credits have been refunded.",
        ) from exc


@router.get("", response_model=ImageJobListResponse)
def list_images(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=50),
):
    service = ImageGenerationService(db)
    jobs = service.list_jobs_for_user(current_user.id, limit=limit)
    return ImageJobListResponse(jobs=[_serialize_job(job) for job in jobs])


@router.get("/{job_id}", response_model=ImageJobResponse)
def get_image_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = ImageGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Image job not found.")
    return _serialize_job(job)


@router.get("/{job_id}/files/{index}")
def download_image_file(
    job_id: str,
    index: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = ImageGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Image job not found.")

    paths = job.output_paths or []
    if index < 0 or index >= len(paths):
        raise HTTPException(status_code=404, detail="Image file not found.")

    file_path = Path(paths[index]).resolve()
    allowed_dir = get_image_output_dir()
    try:
        file_path.relative_to(allowed_dir)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Invalid image path.") from exc

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Generated image file is missing on disk.")

    suffix = file_path.suffix.lower()
    media_type = (
        "image/jpeg"
        if suffix in {".jpg", ".jpeg"}
        else "image/webp"
        if suffix == ".webp"
        else "image/png"
    )
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=f"trelon-image-{job.id}-{index + 1}{suffix or '.png'}",
    )
