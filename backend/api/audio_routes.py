from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.api.audio_schemas import (
    AudioCreateRequest,
    AudioJobListResponse,
    AudioJobResponse,
    AudioModelOptionResponse,
    AudioOptionsResponse,
)
from backend.auth.dependencies import get_current_user
from backend.database.connection import get_db
from backend.database.models import AudioJobDB, UserDB
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
)
from backend.services.audio_generation_service import (
    AudioGenerationService,
    get_audio_output_dir,
)

router = APIRouter(
    prefix="/api/v1/audio",
    tags=["audio"],
)


def _serialize_job(job: AudioJobDB) -> AudioJobResponse:
    audio_url = (
        f"/api/v1/audio/{job.id}/file"
        if job.status == "completed" and job.output_path
        else None
    )
    return AudioJobResponse(
        job_id=job.id,
        status=job.status,
        category=job.category,
        provider=job.provider,
        model=job.model,
        prompt=job.prompt,
        duration_seconds=job.duration_seconds,
        charged_credits=AudioGenerationService.charged_credits_from_micros(
            job.charged_credits_micros
        ),
        audio_url=audio_url,
        latency_ms=job.latency_ms,
        error=job.error,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


@router.get("/options", response_model=AudioOptionsResponse)
def get_audio_options(
    db: Session = Depends(get_db),
    category: str | None = Query(default=None),
):
    service = AudioGenerationService(db)
    models, unavailable = service.list_options(category=category)
    return AudioOptionsResponse(
        models=[AudioModelOptionResponse(**item) for item in models],
        unavailable_models=unavailable,
    )


@router.post("", response_model=AudioJobResponse)
def create_audio(
    payload: AudioCreateRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    service = AudioGenerationService(db)
    resolved_idem = idempotency_key or x_idempotency_key
    try:
        job = service.generate_audio(
            user_id=current_user.id,
            prompt=payload.prompt,
            model=payload.model,
            duration_seconds=payload.duration_seconds,
            lyrics=payload.lyrics,
            instrumental=payload.instrumental,
            loop=payload.loop,
            language=payload.language,
            voice=payload.voice,
            speed=payload.speed,
            idempotency_key=resolved_idem,
        )
        return _serialize_job(job)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except VideoProviderQuotaError as exc:
        raise HTTPException(
            status_code=502,
            detail="Audio provider capacity is temporarily exhausted. Please try another model or retry shortly. Your credits have been refunded.",
        ) from exc
    except VideoProviderTimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="Audio generation timed out with the upstream provider. Try a shorter duration or retry. Your credits have been refunded.",
        ) from exc
    except VideoProviderError as exc:
        raw_msg = str(exc).lower()
        if any(
            token in raw_msg
            for token in ("422", "validation", "invalid", "lyrics", "character", "language", "unsupported", "length")
        ):
            hint = (
                "The audio model rejected this prompt or lyrics format. "
                "For Odia/regional songs, try Romanized lyrics (e.g. 'Nua swapna ra nua bhasa') without emojis, "
                "or switch to ACE-Step Indian Songs. Your credits have been refunded."
            )
        else:
            hint = (
                "Audio generation failed with the upstream provider. "
                "Try switching models (e.g. ACE-Step Indian Songs) or using Romanized lyrics without emojis. "
                "Your credits have been refunded."
            )
        raise HTTPException(status_code=502, detail=hint) from exc


@router.get("", response_model=AudioJobListResponse)
def list_audio(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=50),
):
    service = AudioGenerationService(db)
    jobs = service.list_jobs_for_user(current_user.id, limit=limit)
    return AudioJobListResponse(jobs=[_serialize_job(job) for job in jobs])


@router.get("/{job_id}", response_model=AudioJobResponse)
def get_audio_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = AudioGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Audio job not found.")
    return _serialize_job(job)


@router.get("/{job_id}/file")
def download_audio_file(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = AudioGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None or not job.output_path:
        raise HTTPException(status_code=404, detail="Audio file not found.")

    file_path = Path(job.output_path).resolve()
    allowed_dir = get_audio_output_dir()
    try:
        file_path.relative_to(allowed_dir)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Invalid audio path.") from exc

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Generated audio file is missing on disk.")

    suffix = file_path.suffix.lower()
    media_type = (
        "audio/mpeg"
        if suffix == ".mp3"
        else "audio/flac"
        if suffix == ".flac"
        else "audio/ogg"
        if suffix == ".ogg"
        else "audio/wav"
    )
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=f"trelon-audio-{job.id}{suffix or '.wav'}",
    )
