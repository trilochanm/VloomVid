from __future__ import annotations

from pathlib import Path
import threading
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.api.audio_schemas import AudioModelOptionResponse
from backend.api.avatar_schemas import (
    AvatarJobListResponse,
    AvatarJobResponse,
    AvatarModelOptionResponse,
    AvatarOptionsResponse,
)
from backend.auth.dependencies import get_current_user
from backend.config import settings
from backend.database.connection import get_db
from backend.database.models import AvatarJobDB, UserDB
from backend.services.avatar_generation_service import (
    AvatarGenerationService,
    get_avatar_output_dir,
    get_avatar_upload_dir,
    run_avatar_job_background,
)

MAX_PORTRAIT_BYTES = 10 * 1024 * 1024
MAX_AUDIO_BYTES = 20 * 1024 * 1024

IMAGE_SIGNATURES = (
    (".jpg", lambda d: d.startswith(b"\xff\xd8\xff")),
    (".png", lambda d: d.startswith(b"\x89PNG\r\n\x1a\n")),
    (".webp", lambda d: d.startswith(b"RIFF") and d[8:12] == b"WEBP"),
)

AUDIO_SIGNATURES = (
    (".wav", lambda d: d.startswith(b"RIFF") and d[8:12] == b"WAVE"),
    (".mp3", lambda d: d.startswith(b"ID3") or d.startswith(b"\xff\xfb") or d.startswith(b"\xff\xf3") or d.startswith(b"\xff\xf2")),
    (".flac", lambda d: d.startswith(b"fLaC")),
    (".ogg", lambda d: d.startswith(b"OggS")),
    (".m4a", lambda d: len(d) > 8 and d[4:8] == b"ftyp"),
)

router = APIRouter(
    prefix="/api/v1/avatars",
    tags=["avatars"],
)


def _serialize_job(job: AvatarJobDB) -> AvatarJobResponse:
    video_url = (
        f"/api/v1/avatars/{job.id}/file"
        if job.status == "completed" and job.output_path
        else None
    )
    return AvatarJobResponse(
        job_id=job.id,
        status=job.status,
        provider=job.provider,
        model=job.model,
        input_mode=job.input_mode,
        resolution=job.resolution,
        duration_seconds=job.duration_seconds,
        charged_credits=AvatarGenerationService.charged_credits_from_micros(
            job.charged_credits_micros
        ),
        video_url=video_url,
        latency_ms=job.latency_ms,
        error=job.error,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


def _detect_ext(data: bytes, signatures: tuple) -> str | None:
    for ext, matcher in signatures:
        if matcher(data):
            return ext
    return None


@router.get("/options", response_model=AvatarOptionsResponse)
def get_avatar_options(
    db: Session = Depends(get_db),
    resolution: str | None = Query(default=None),
):
    service = AvatarGenerationService(db)
    models, voice_models, unavailable = service.list_options(resolution=resolution)
    return AvatarOptionsResponse(
        models=[AvatarModelOptionResponse(**m) for m in models],
        voice_models=[AudioModelOptionResponse(**v) for v in voice_models],
        unavailable_models=unavailable,
    )


@router.post("", response_model=AvatarJobResponse)
async def create_avatar_video(
    background_tasks: BackgroundTasks,
    image: UploadFile = File(...),
    audio: UploadFile | None = File(default=None),
    model: str = Form(default="kling-avatar-standard"),
    input_mode: str = Form(default="script"),
    script: str | None = Form(default=None),
    tts_model: str | None = Form(default=None),
    language: str | None = Form(default=None),
    voice: str | None = Form(default=None),
    resolution: str | None = Form(default=None),
    duration_seconds: int = Form(default=5),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    x_idempotency_key: str | None = Header(default=None, alias="X-Idempotency-Key"),
):
    image_bytes = await image.read(MAX_PORTRAIT_BYTES + 1)
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Portrait image file is required.")
    if len(image_bytes) > MAX_PORTRAIT_BYTES:
        raise HTTPException(status_code=400, detail="Portrait image must be 10 MB or smaller.")

    img_ext = _detect_ext(image_bytes, IMAGE_SIGNATURES)
    if img_ext is None:
        raise HTTPException(
            status_code=400,
            detail="Unsupported portrait image format. Upload JPEG, PNG, or WebP.",
        )

    upload_dir = get_avatar_upload_dir()
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_image = upload_dir / f"portrait_{uuid4().hex[:16]}{img_ext}"
    saved_image.write_bytes(image_bytes)

    saved_audio: Path | None = None
    if audio is not None and audio.filename:
        audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            saved_image.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Audio file must be 20 MB or smaller.")
        if audio_bytes:
            aud_ext = _detect_ext(audio_bytes, AUDIO_SIGNATURES)
            if aud_ext is None:
                saved_image.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=400,
                    detail="Unsupported audio format. Upload WAV, MP3, M4A, FLAC, or OGG.",
                )
            saved_audio = upload_dir / f"voice_{uuid4().hex[:16]}{aud_ext}"
            saved_audio.write_bytes(audio_bytes)

    service = AvatarGenerationService(db)
    resolved_idem = idempotency_key or x_idempotency_key
    try:
        job = service.create_job(
            user_id=current_user.id,
            model=model,
            input_mode=input_mode,
            image_path=str(saved_image),
            audio_path=str(saved_audio) if saved_audio else None,
            script=script,
            tts_model=tts_model,
            language=language,
            voice=voice,
            resolution=resolution,
            duration_seconds=duration_seconds,
            idempotency_key=resolved_idem,
        )
    except ValueError as exc:
        saved_image.unlink(missing_ok=True)
        if saved_audio is not None:
            saved_audio.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if job.status == "queued":
        if settings.VIDEO_PROVIDER.strip().lower() == "mock":
            background_tasks.add_task(run_avatar_job_background, job.id)
        else:
            thread = threading.Thread(
                target=run_avatar_job_background,
                args=(job.id,),
                daemon=True,
                name=f"avatar-{job.id}",
            )
            thread.start()

    return _serialize_job(job)


@router.get("", response_model=AvatarJobListResponse)
def list_avatar_videos(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
    limit: int = Query(default=20, ge=1, le=50),
):
    service = AvatarGenerationService(db)
    jobs = service.list_jobs_for_user(current_user.id, limit=limit)
    return AvatarJobListResponse(jobs=[_serialize_job(job) for job in jobs])


@router.get("/{job_id}", response_model=AvatarJobResponse)
def get_avatar_video(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = AvatarGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Avatar video job not found.")
    return _serialize_job(job)


@router.get("/{job_id}/file")
def download_avatar_video(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    service = AvatarGenerationService(db)
    job = service.get_job_for_user(job_id, current_user.id)
    if job is None or not job.output_path:
        raise HTTPException(status_code=404, detail="Avatar video file not found.")

    file_path = Path(job.output_path).resolve()
    allowed_dir = get_avatar_output_dir()
    try:
        file_path.relative_to(allowed_dir)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Invalid avatar video path.") from exc

    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Generated avatar video file is missing on disk.")

    return FileResponse(
        path=str(file_path),
        media_type="video/mp4",
        filename=f"trelon-avatar-{job.id}.mp4",
    )
