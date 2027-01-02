from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import logging
from pathlib import Path
import time
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.connection import SessionLocal
from backend.database.models import AvatarJobDB
from backend.providers.fal_audio import get_audio_provider
from backend.providers.fal_avatar import get_avatar_provider
from backend.services.audio_catalog import estimate_audio_cost, get_audio_model
from backend.services.audio_generation_service import AudioGenerationService
from backend.services.avatar_catalog import (
    AvatarModelSpec,
    estimate_avatar_cost,
    get_avatar_model,
    list_avatar_models,
)
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT

logger = logging.getLogger(__name__)


def get_avatar_output_dir() -> Path:
    return (Path(settings.OUTPUT_DIR) / "avatars").resolve()


def get_avatar_upload_dir() -> Path:
    return (Path(settings.OUTPUT_DIR) / "avatar_uploads").resolve()


class AvatarGenerationService:
    """Orchestrates Talking AI Avatar generation with script-to-voice or audio-upload input."""

    def __init__(self, db: Session, avatar_provider=None, audio_provider=None):
        self.db = db
        self.credit_service = CreditService(db)
        self._avatar_provider = avatar_provider
        self._audio_provider = audio_provider

    def _resolve_avatar_provider(self):
        return (
            self._avatar_provider
            if self._avatar_provider is not None
            else get_avatar_provider()
        )

    def _resolve_audio_provider(self, provider_name: str):
        return (
            self._audio_provider
            if self._audio_provider is not None
            else get_audio_provider(provider_name)
        )

    def is_model_available(self, spec: AvatarModelSpec) -> tuple[bool, str | None]:
        if settings.VIDEO_PROVIDER.strip().lower() == "mock":
            return True, None
        if spec.provider == "fal" and not settings.FAL_KEY:
            return False, "FAL_KEY is not configured."
        return True, None

    def list_options(
        self,
        *,
        resolution: str | None = None,
    ) -> tuple[list[dict], list[dict], list[str]]:
        available: list[dict] = []
        unavailable: list[str] = []

        for spec in list_avatar_models():
            ok, reason = self.is_model_available(spec)
            if not ok:
                unavailable.append(f"{spec.name}: {reason}")
                continue

            req_res = (resolution or "").strip().lower()
            effective_res = (
                req_res
                if req_res and req_res in spec.supported_resolutions
                else (spec.supported_resolutions[0] if spec.supported_resolutions else None)
            )

            credits_by_duration: dict[str, int] = {}
            max_cost_usd = Decimal("0")
            for dur in spec.durations_seconds:
                est = estimate_avatar_cost(
                    spec,
                    duration_seconds=dur,
                    resolution=effective_res,
                )
                credits_by_duration[str(dur)] = est.customer_credits
                dur_usd = Decimal(est.provider_cost_usd_micros) / Decimal("1000000")
                if dur_usd > max_cost_usd:
                    max_cost_usd = dur_usd

            available.append(
                {
                    "provider": spec.provider,
                    "model": spec.model,
                    "name": spec.name,
                    "tier_badge": spec.tier_badge,
                    "description": spec.description,
                    "supported_resolutions": list(spec.supported_resolutions),
                    "durations_seconds": list(spec.durations_seconds),
                    "estimated_credits_by_duration": credits_by_duration,
                    "within_job_budget": float(max_cost_usd) <= settings.VIDEO_MAX_JOB_COST_USD,
                }
            )

        available.sort(
            key=lambda item: (
                min(item["estimated_credits_by_duration"].values())
                if item["estimated_credits_by_duration"]
                else 999999,
                item["name"],
            )
        )

        # Also expose available TTS voice models for script-to-avatar mode
        audio_service = AudioGenerationService(self.db)
        voice_models, _ = audio_service.list_options(category="voice")

        return available, voice_models, unavailable

    def create_job(
        self,
        *,
        user_id: str,
        model: str,
        input_mode: str,
        image_path: str,
        audio_path: str | None = None,
        script: str | None = None,
        tts_model: str | None = None,
        language: str | None = None,
        voice: str | None = None,
        resolution: str | None = None,
        duration_seconds: int = 5,
        idempotency_key: str | None = None,
    ) -> AvatarJobDB:
        clean_mode = (input_mode or "script").strip().lower()
        if clean_mode not in {"script", "audio"}:
            raise ValueError("input_mode must be 'script' or 'audio'.")

        clean_idem = (idempotency_key or "").strip()[:128] or None
        if clean_idem:
            existing = self.db.scalar(
                select(AvatarJobDB)
                .where(
                    AvatarJobDB.user_id == user_id,
                    AvatarJobDB.idempotency_key == clean_idem,
                    AvatarJobDB.status != "failed",
                )
                .order_by(AvatarJobDB.created_at.desc())
            )
            if existing is not None:
                return existing

        spec = get_avatar_model(model)
        if spec is None:
            raise ValueError(f"Unsupported avatar model '{model}'.")

        ok, reason = self.is_model_available(spec)
        if not ok:
            raise ValueError(reason or f"Avatar model '{spec.name}' is currently unavailable.")

        clean_script = (script or "").strip() or None
        extra_tts_cost_micros = 0
        resolved_tts_model: str | None = None
        resolved_language: str | None = None
        resolved_voice: str | None = None

        if clean_mode == "script":
            if not clean_script:
                raise ValueError("Enter a speech script for Script-to-Avatar mode.")
            if len(clean_script) > 1500:
                raise ValueError("Avatar speech script must be 1500 characters or fewer.")

            tts_spec = get_audio_model(tts_model or "elevenlabs-v3-indic")
            if tts_spec is None or tts_spec.category != "voice":
                raise ValueError(f"Unsupported voice model '{tts_model}'.")

            audio_svc = AudioGenerationService(self.db)
            tts_ok, tts_reason = audio_svc.is_model_available(tts_spec)
            if not tts_ok:
                raise ValueError(tts_reason or f"Voice model '{tts_spec.name}' is unavailable.")

            resolved_language = (language or "").strip().lower() or (
                tts_spec.supported_languages[0] if tts_spec.supported_languages else "en"
            )
            if tts_spec.supported_languages and resolved_language not in tts_spec.supported_languages:
                raise ValueError(
                    f"Language '{resolved_language}' is not supported by {tts_spec.name}."
                )
            resolved_voice = (voice or "").strip() or tts_spec.default_voice
            resolved_tts_model = tts_spec.model
            tts_est = estimate_audio_cost(tts_spec, text_length=len(clean_script))
            extra_tts_cost_micros = tts_est.provider_cost_usd_micros
        else:
            if not audio_path or not Path(audio_path).is_file():
                raise ValueError("Upload an audio file (MP3/WAV) for Audio-to-Avatar mode.")

        estimate = estimate_avatar_cost(
            spec,
            duration_seconds=duration_seconds,
            resolution=resolution,
            extra_tts_cost_usd_micros=extra_tts_cost_micros,
        )

        provider_cost_usd = Decimal(estimate.provider_cost_usd_micros) / Decimal("1000000")
        if float(provider_cost_usd) > settings.VIDEO_MAX_JOB_COST_USD:
            raise ValueError("Estimated avatar video cost exceeds the per-job budget limit.")

        job_id = f"avt_{uuid4().hex[:16]}"
        job = AvatarJobDB(
            id=job_id,
            user_id=user_id,
            idempotency_key=clean_idem,
            provider=spec.provider,
            model=spec.model,
            status="queued",
            input_mode=clean_mode,
            script=clean_script,
            resolution=estimate.resolution,
            duration_seconds=estimate.duration_seconds,
            image_path=image_path,
            audio_path=audio_path,
            generation_settings={
                "fal_model_id": spec.fal_model_id,
                "tts_model": resolved_tts_model,
                "language": resolved_language,
                "voice": resolved_voice,
                "gross_margin_pct": estimate.gross_margin_pct,
            },
            estimated_cost_usd_micros=estimate.provider_cost_usd_micros,
            charged_credits_micros=estimate.charged_credits_micros,
        )
        self.db.add(job)
        self.db.commit()

        # Charge credits BEFORE background execution begins
        try:
            self.credit_service.charge_credits(
                user_id=user_id,
                amount_microcredits=estimate.charged_credits_micros,
                reference_id=job_id,
                description=f"Avatar video ({spec.name}, {estimate.duration_seconds}s)",
            )
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            job.status = "failed"
            job.error = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            raise

        self.db.refresh(job)
        return job

    def process_job(self, job_id: str) -> AvatarJobDB | None:
        job = self.db.get(AvatarJobDB, job_id)
        if job is None or job.status not in {"queued", "processing"}:
            return job

        spec = get_avatar_model(job.model)
        if spec is None:
            self._fail_and_refund(job, f"Unknown avatar model '{job.model}'.", 0)
            return job

        job.status = "processing"
        self.db.commit()

        started = time.perf_counter()
        try:
            audio_path = job.audio_path
            if job.input_mode == "script":
                gen_cfg = job.generation_settings or {}
                tts_spec = get_audio_model(gen_cfg.get("tts_model") or "elevenlabs-v3-indic")
                if tts_spec is None:
                    raise ValueError("Configured TTS model for avatar script is unavailable.")
                tts_provider = self._resolve_audio_provider(tts_spec.provider)
                tts_res = tts_provider.generate(
                    spec=tts_spec,
                    prompt=job.script or "",
                    output_dir=get_avatar_upload_dir(),
                    job_id=f"{job.id}_voice",
                    duration_seconds=job.duration_seconds,
                    language=gen_cfg.get("language"),
                    voice=gen_cfg.get("voice"),
                    speed=1.0,
                )
                audio_path = tts_res.output_path
                job.audio_path = audio_path
                self.db.commit()

            if not audio_path:
                raise ValueError("No driving audio file available for avatar generation.")

            avatar_provider = self._resolve_avatar_provider()
            result = avatar_provider.generate(
                spec=spec,
                image_path=job.image_path,
                audio_path=audio_path,
                output_dir=get_avatar_output_dir(),
                job_id=job.id,
                resolution=job.resolution,
            )

            elapsed_ms = int((time.perf_counter() - started) * 1000)
            job.status = "completed"
            job.output_path = result.output_path
            job.provider_request_id = result.provider_request_id
            job.actual_cost_usd_micros = job.estimated_cost_usd_micros
            job.latency_ms = elapsed_ms
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(job)
            return job
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.exception("Avatar video generation failed for job %s: %s", job.id, exc)
            self._fail_and_refund(job, str(exc), elapsed_ms)
            return job

    def _fail_and_refund(self, job: AvatarJobDB, error_msg: str, elapsed_ms: int) -> None:
        job.status = "failed"
        job.error = error_msg
        job.latency_ms = elapsed_ms
        job.completed_at = datetime.now(timezone.utc)
        self.db.commit()

        if job.charged_credits_micros and job.charged_credits_micros > 0:
            try:
                self.credit_service.refund_credits(
                    user_id=job.user_id,
                    amount_microcredits=job.charged_credits_micros,
                    reference_id=f"avt-refund-{job.id}",
                    description=f"Refund for failed avatar video ({job.model})",
                )
                self.db.commit()
            except Exception as refund_exc:
                self.db.rollback()
                logger.error("Failed to refund credits for avatar job %s: %s", job.id, refund_exc)

    def get_job_for_user(self, job_id: str, user_id: str) -> AvatarJobDB | None:
        return self.db.scalar(
            select(AvatarJobDB).where(
                AvatarJobDB.id == job_id,
                AvatarJobDB.user_id == user_id,
            )
        )

    def list_jobs_for_user(self, user_id: str, limit: int = 20) -> list[AvatarJobDB]:
        return list(
            self.db.scalars(
                select(AvatarJobDB)
                .where(AvatarJobDB.user_id == user_id)
                .order_by(AvatarJobDB.created_at.desc())
                .limit(max(1, min(limit, 50)))
            )
        )

    @staticmethod
    def charged_credits_from_micros(micros: int | None) -> int:
        if not micros:
            return 0
        return int(round(micros / MICROCREDITS_PER_CREDIT))


def run_avatar_job_background(job_id: str) -> None:
    """Entry point for FastAPI BackgroundTasks with an isolated DB session."""
    db = SessionLocal()
    try:
        service = AvatarGenerationService(db)
        service.process_job(job_id)
    finally:
        db.close()
