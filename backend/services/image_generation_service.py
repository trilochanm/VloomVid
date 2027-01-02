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
from backend.database.models import ImageJobDB
from backend.providers.fal_image import get_image_provider
from backend.services.credit_service import CreditService, MICROCREDITS_PER_CREDIT
from backend.services.image_catalog import (
    ImageModelSpec,
    estimate_image_cost,
    get_image_model,
    list_image_models,
)

logger = logging.getLogger(__name__)


def get_image_output_dir() -> Path:
    return (Path(settings.OUTPUT_DIR) / "images").resolve()


class ImageGenerationService:
    """Orchestrates affordable AI image generation with atomic credit billing and auto-refunds."""

    def __init__(self, db: Session, provider=None):
        self.db = db
        self.credit_service = CreditService(db)
        self._provider = provider

    def _resolve_provider(self):
        return self._provider if self._provider is not None else get_image_provider()

    def is_model_available(self, spec: ImageModelSpec) -> tuple[bool, str | None]:
        if spec.provider == "fal":
            if settings.VIDEO_PROVIDER.strip().lower() == "mock":
                return True, None
            if not settings.FAL_KEY:
                return False, "FAL_KEY is not configured."
        return True, None

    def list_options(
        self,
        *,
        aspect_ratio: str = "1:1",
        num_images: int = 1,
    ) -> tuple[list[dict], list[str]]:
        available: list[dict] = []
        unavailable: list[str] = []

        for spec in list_image_models():
            ok, reason = self.is_model_available(spec)
            if not ok:
                unavailable.append(f"{spec.name}: {reason}")
                continue

            credits_by_tier: dict[str, int] = {}
            max_cost_usd = Decimal("0")
            for tier in spec.supported_quality_tiers:
                est = estimate_image_cost(
                    spec,
                    aspect_ratio=aspect_ratio if aspect_ratio in spec.supported_aspect_ratios else spec.supported_aspect_ratios[0],
                    quality_tier=tier,
                    num_images=min(num_images, spec.max_num_images),
                )
                credits_by_tier[tier] = est.customer_credits
                tier_usd = Decimal(est.provider_cost_usd_micros) / Decimal("1000000")
                if tier_usd > max_cost_usd:
                    max_cost_usd = tier_usd

            available.append(
                {
                    "provider": spec.provider,
                    "model": spec.model,
                    "name": spec.name,
                    "tier_badge": spec.tier_badge,
                    "description": spec.description,
                    "supported_aspect_ratios": list(spec.supported_aspect_ratios),
                    "supported_quality_tiers": list(spec.supported_quality_tiers),
                    "max_num_images": spec.max_num_images,
                    "estimated_credits_by_tier": credits_by_tier,
                    "within_job_budget": float(max_cost_usd) <= settings.VIDEO_MAX_JOB_COST_USD,
                }
            )

        available.sort(
            key=lambda item: (
                min(item["estimated_credits_by_tier"].values()) if item["estimated_credits_by_tier"] else 999999,
                item["name"],
            )
        )
        return available, unavailable

    def generate_image(
        self,
        *,
        user_id: str,
        prompt: str,
        model: str,
        aspect_ratio: str = "1:1",
        quality_tier: str = "standard",
        num_images: int = 1,
        negative_prompt: str | None = None,
        idempotency_key: str | None = None,
    ) -> ImageJobDB:
        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Prompt cannot be empty.")
        if len(clean_prompt) > 2000:
            raise ValueError("Prompt must be 2000 characters or fewer.")

        clean_idem = (idempotency_key or "").strip()[:128] or None
        if clean_idem:
            existing = self.db.scalar(
                select(ImageJobDB)
                .where(
                    ImageJobDB.user_id == user_id,
                    ImageJobDB.idempotency_key == clean_idem,
                    ImageJobDB.status != "failed",
                )
                .order_by(ImageJobDB.created_at.desc())
            )
            if existing is not None:
                return existing

        spec = get_image_model(model)
        if spec is None:
            raise ValueError(f"Unsupported image model '{model}'.")

        ok, reason = self.is_model_available(spec)
        if not ok:
            raise ValueError(reason or f"Image model '{spec.name}' is currently unavailable.")

        effective_tier = (
            quality_tier
            if quality_tier in spec.supported_quality_tiers
            else spec.supported_quality_tiers[0]
        )
        estimate = estimate_image_cost(
            spec,
            aspect_ratio=aspect_ratio,
            quality_tier=effective_tier,
            num_images=num_images,
        )

        provider_cost_usd = Decimal(estimate.provider_cost_usd_micros) / Decimal("1000000")
        if float(provider_cost_usd) > settings.VIDEO_MAX_JOB_COST_USD:
            raise ValueError("Estimated image generation cost exceeds the per-job budget limit.")

        job_id = f"img_{uuid4().hex[:16]}"
        job = ImageJobDB(
            id=job_id,
            user_id=user_id,
            idempotency_key=clean_idem,
            prompt=clean_prompt,
            negative_prompt=(negative_prompt or "").strip() or None,
            provider=spec.provider,
            model=spec.model,
            status="processing",
            aspect_ratio=aspect_ratio,
            quality_tier=effective_tier,
            num_images=num_images,
            width=estimate.width,
            height=estimate.height,
            output_paths=[],
            generation_settings={
                "fal_model_id": spec.fal_model_id,
                "megapixels": estimate.megapixels,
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
                description=f"Image generation ({spec.name}, {aspect_ratio}, {effective_tier}, x{num_images})",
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
            provider = self._resolve_provider()
            result = provider.generate(
                spec=spec,
                prompt=clean_prompt,
                output_dir=get_image_output_dir(),
                job_id=job_id,
                aspect_ratio=aspect_ratio,
                width=estimate.width,
                height=estimate.height,
                num_images=num_images,
                negative_prompt=job.negative_prompt,
            )
            elapsed_ms = int((time.perf_counter() - started) * 1000)

            job.status = "completed"
            job.output_paths = result.output_paths
            job.provider_request_id = result.provider_request_id
            job.width = result.width
            job.height = result.height
            job.actual_cost_usd_micros = estimate.provider_cost_usd_micros
            job.latency_ms = elapsed_ms
            job.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(job)
            return job
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.exception("Image generation failed for job %s: %s", job_id, exc)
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
                    reference_id=f"img-refund-{job_id}",
                    description=f"Refund for failed image generation ({spec.name})",
                )
                self.db.commit()
            except Exception as refund_exc:
                self.db.rollback()
                logger.error("Failed to refund credits for image job %s: %s", job_id, refund_exc)

            raise

    def get_job_for_user(self, job_id: str, user_id: str) -> ImageJobDB | None:
        return self.db.scalar(
            select(ImageJobDB).where(
                ImageJobDB.id == job_id,
                ImageJobDB.user_id == user_id,
            )
        )

    def list_jobs_for_user(self, user_id: str, limit: int = 20) -> list[ImageJobDB]:
        return list(
            self.db.scalars(
                select(ImageJobDB)
                .where(ImageJobDB.user_id == user_id)
                .order_by(ImageJobDB.created_at.desc())
                .limit(max(1, min(limit, 50)))
            )
        )

    @staticmethod
    def charged_credits_from_micros(micros: int | None) -> int:
        if not micros:
            return 0
        return int(round(micros / MICROCREDITS_PER_CREDIT))
