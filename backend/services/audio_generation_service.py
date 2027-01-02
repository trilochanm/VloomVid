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
from backend.database.models import AudioJobDB
from backend.providers.fal_audio import get_audio_provider
from backend.services.audio_catalog import (
    AudioModelSpec,
    INDIAN_LANGUAGE_OPTIONS,
    estimate_audio_cost,
    get_audio_model,
    list_audio_models,
)
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT

logger = logging.getLogger(__name__)


def get_audio_output_dir() -> Path:
    return (Path(settings.OUTPUT_DIR) / "audio").resolve()


class AudioGenerationService:
    """Orchestrates affordable AI music and SFX generation with atomic billing and auto-refunds."""

    def __init__(self, db: Session, provider=None):
        self.db = db
        self.credit_service = CreditService(db)
        self._provider = provider

    def _resolve_provider(self, provider_name: str = "fal"):
        return self._provider if self._provider is not None else get_audio_provider(provider_name)

    def is_model_available(self, spec: AudioModelSpec) -> tuple[bool, str | None]:
        if settings.VIDEO_PROVIDER.strip().lower() == "mock":
            return True, None
        if spec.provider == "fal":
            if not settings.FAL_KEY:
                return False, "FAL_KEY is not configured."
        elif spec.provider == "sarvam":
            if not settings.SARVAM_API_KEY:
                return False, "SARVAM_API_KEY is not configured."
        return True, None

    def list_options(
        self,
        *,
        category: str | None = None,
    ) -> tuple[list[dict], list[str]]:
        available: list[dict] = []
        unavailable: list[str] = []

        for spec in list_audio_models(category=category):
            ok, reason = self.is_model_available(spec)
            if not ok:
                unavailable.append(f"{spec.name}: {reason}")
                continue

            credits_by_duration: dict[str, int] = {}
            estimated_credits_per_1k_chars: int | None = None
            max_cost_usd = Decimal("0")

            if spec.billing_unit == "1k_chars":
                est_250 = estimate_audio_cost(spec, text_length=250)
                est_1k = estimate_audio_cost(spec, text_length=1000)
                credits_by_duration[str(spec.durations_seconds[0])] = est_250.customer_credits
                estimated_credits_per_1k_chars = est_1k.customer_credits
                max_cost_usd = Decimal(est_1k.provider_cost_usd_micros) / Decimal("1000000")
            else:
                for dur in spec.durations_seconds:
                    est = estimate_audio_cost(spec, duration_seconds=dur)
                    credits_by_duration[str(dur)] = est.customer_credits
                    dur_usd = Decimal(est.provider_cost_usd_micros) / Decimal("1000000")
                    if dur_usd > max_cost_usd:
                        max_cost_usd = dur_usd

            lang_lookup = {item["code"]: item for item in INDIAN_LANGUAGE_OPTIONS}
            languages_payload = [
                lang_lookup[code] for code in spec.supported_languages if code in lang_lookup
            ]

            available.append(
                {
                    "provider": spec.provider,
                    "model": spec.model,
                    "name": spec.name,
                    "category": spec.category,
                    "billing_unit": spec.billing_unit,
                    "tier_badge": spec.tier_badge,
                    "description": spec.description,
                    "durations_seconds": list(spec.durations_seconds),
                    "estimated_credits_by_duration": credits_by_duration,
                    "estimated_credits_per_1k_chars": estimated_credits_per_1k_chars,
                    "supports_instrumental": spec.supports_instrumental,
                    "supports_lyrics": spec.supports_lyrics,
                    "requires_lyrics": spec.requires_lyrics,
                    "supports_loop": spec.supports_loop,
                    "supported_languages": languages_payload,
                    "voices": list(spec.voices),
                    "default_voice": spec.default_voice,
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
        return available, unavailable

    def generate_audio(
        self,
        *,
        user_id: str,
        prompt: str,
        model: str,
        duration_seconds: int | None = None,
        lyrics: str | None = None,
        instrumental: bool = False,
        loop: bool = False,
        language: str | None = None,
        voice: str | None = None,
        speed: float | None = None,
        idempotency_key: str | None = None,
    ) -> AudioJobDB:
        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Prompt cannot be empty.")
        if len(clean_prompt) > 2000:
            raise ValueError("Prompt must be 2000 characters or fewer.")

        clean_idem = (idempotency_key or "").strip()[:128] or None
        if clean_idem:
            existing = self.db.scalar(
                select(AudioJobDB)
                .where(
                    AudioJobDB.user_id == user_id,
                    AudioJobDB.idempotency_key == clean_idem,
                    AudioJobDB.status != "failed",
                )
                .order_by(AudioJobDB.created_at.desc())
            )
            if existing is not None:
                return existing

        spec = get_audio_model(model)
        if spec is None:
            raise ValueError(f"Unsupported audio model '{model}'.")

        ok, reason = self.is_model_available(spec)
        if not ok:
            raise ValueError(reason or f"Audio model '{spec.name}' is currently unavailable.")

        clean_lyrics = (lyrics or "").strip() or None
        if spec.requires_lyrics:
            if not clean_lyrics or len(clean_lyrics) < 10:
                raise ValueError(
                    f"{spec.name} requires song lyrics (at least 10 characters, e.g. [verse] / [chorus])."
                )
            if len(clean_lyrics) > 3000:
                raise ValueError("Lyrics must be 3000 characters or fewer.")
            if spec.model == "minimax-music" and (len(clean_prompt) < 10 or len(clean_prompt) > 300):
                raise ValueError(
                    f"{spec.name} style prompt must be between 10 and 300 characters."
                )

        clean_language = (language or "").strip().lower() or None
        if clean_language and spec.supported_languages and clean_language not in spec.supported_languages:
            raise ValueError(
                f"Language '{clean_language}' is not supported by {spec.name}."
            )

        clean_voice = (voice or "").strip() or spec.default_voice
        if clean_voice and spec.voices:
            valid_voice_ids = {v["id"] for v in spec.voices}
            if clean_voice not in valid_voice_ids:
                raise ValueError(f"Voice '{clean_voice}' is not supported by {spec.name}.")

        resolved_speed = float(speed) if speed is not None else 1.0
        if not (0.5 <= resolved_speed <= 2.0):
            raise ValueError("Speech speed must be between 0.5 and 2.0.")

        resolved_duration = (
            duration_seconds
            if duration_seconds is not None
            else spec.durations_seconds[0]
        )
        estimate = estimate_audio_cost(
            spec,
            duration_seconds=resolved_duration,
            text_length=len(clean_prompt) if spec.billing_unit == "1k_chars" else None,
        )

        provider_cost_usd = Decimal(estimate.provider_cost_usd_micros) / Decimal("1000000")
        if float(provider_cost_usd) > settings.VIDEO_MAX_JOB_COST_USD:
            raise ValueError("Estimated audio generation cost exceeds the per-job budget limit.")

        job_id = f"aud_{uuid4().hex[:16]}"
        job = AudioJobDB(
            id=job_id,
            user_id=user_id,
            idempotency_key=clean_idem,
            category=spec.category,
            prompt=clean_prompt,
            lyrics=clean_lyrics if spec.supports_lyrics else None,
            provider=spec.provider,
            model=spec.model,
            status="processing",
            duration_seconds=estimate.duration_seconds,
            generation_settings={
                "fal_model_id": spec.fal_model_id,
                "instrumental": bool(instrumental) if spec.supports_instrumental else False,
                "loop": bool(loop) if spec.supports_loop else False,
                "language": clean_language,
                "voice": clean_voice,
                "speed": resolved_speed if spec.category == "voice" else None,
                "gross_margin_pct": estimate.gross_margin_pct,
            },
            estimated_cost_usd_micros=estimate.provider_cost_usd_micros,
            charged_credits_micros=estimate.charged_credits_micros,
        )
        self.db.add(job)
        self.db.commit()

        # Charge credits BEFORE calling upstream provider
        try:
            self.credit_service.charge_credits(
                user_id=user_id,
                amount_microcredits=estimate.charged_credits_micros,
                reference_id=job_id,
                description=f"Audio generation ({spec.name}, {estimate.duration_seconds}s)",
            )
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            job.status = "failed"
            job.error = str(exc)
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            raise

        started = time.perf_counter()
        try:
            provider = self._resolve_provider(spec.provider)
            result = provider.generate(
                spec=spec,
                prompt=clean_prompt,
                output_dir=get_audio_output_dir(),
                job_id=job_id,
                duration_seconds=estimate.duration_seconds,
                lyrics=clean_lyrics,
                instrumental=bool(instrumental) if spec.supports_instrumental else False,
                loop=bool(loop) if spec.supports_loop else False,
                language=clean_language,
                voice=clean_voice,
                speed=resolved_speed if spec.category == "voice" else None,
            )
            elapsed_ms = int((time.perf_counter() - started) * 1000)

            job.status = "completed"
            job.output_path = result.output_path
            job.provider_request_id = result.provider_request_id
            job.actual_cost_usd_micros = estimate.provider_cost_usd_micros
            job.latency_ms = elapsed_ms
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(job)
            return job
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.exception("Audio generation failed for job %s: %s", job_id, exc)
            job.status = "failed"
            job.error = str(exc)
            job.latency_ms = elapsed_ms
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()

            # Automatic full credit refund on generation failure
            try:
                self.credit_service.refund_credits(
                    user_id=user_id,
                    amount_microcredits=estimate.charged_credits_micros,
                    reference_id=f"aud-refund-{job_id}",
                    description=f"Refund for failed audio generation ({spec.name})",
                )
                self.db.commit()
            except Exception as refund_exc:
                self.db.rollback()
                logger.error("Failed to refund credits for audio job %s: %s", job_id, refund_exc)

            raise

    def get_job_for_user(self, job_id: str, user_id: str) -> AudioJobDB | None:
        return self.db.scalar(
            select(AudioJobDB).where(
                AudioJobDB.id == job_id,
                AudioJobDB.user_id == user_id,
            )
        )

    def list_jobs_for_user(self, user_id: str, limit: int = 20) -> list[AudioJobDB]:
        return list(
            self.db.scalars(
                select(AudioJobDB)
                .where(AudioJobDB.user_id == user_id)
                .order_by(AudioJobDB.created_at.desc())
                .limit(max(1, min(limit, 50)))
            )
        )

    @staticmethod
    def charged_credits_from_micros(micros: int | None) -> int:
        if not micros:
            return 0
        return int(round(micros / MICROCREDITS_PER_CREDIT))
