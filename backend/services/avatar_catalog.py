from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import math

from backend.config import settings
from backend.services.credit_service import DOLLARS_PER_CREDIT, MICROCREDITS_PER_CREDIT


SUPPORTED_AVATAR_DURATIONS: tuple[int, ...] = (5, 10, 15, 30)


@dataclass(frozen=True)
class AvatarModelSpec:
    model: str
    name: str
    provider: str
    fal_model_id: str
    price_usd_micros_per_second: int
    tier_badge: str
    description: str
    supported_resolutions: tuple[str, ...] = ()
    rates_by_resolution: dict[str, int] = field(default_factory=dict)
    durations_seconds: tuple[int, ...] = SUPPORTED_AVATAR_DURATIONS


@dataclass(frozen=True)
class AvatarCostEstimate:
    duration_seconds: int
    resolution: str | None
    provider_cost_usd_micros: int
    customer_credits: int
    charged_credits_micros: int
    gross_margin_pct: float


# Curated lineup of high-quality, affordable talking-avatar models on fal.ai.
# Ordered in ascending starting credit cost.
AVATAR_MODEL_CATALOG: tuple[AvatarModelSpec, ...] = (
    AvatarModelSpec(
        model="kling-avatar-standard",
        name="Kling AI Avatar Standard",
        provider="fal",
        fal_model_id="fal-ai/kling-video/ai-avatar/v2/standard",
        price_usd_micros_per_second=56_200,  # $0.0562 / sec
        tier_badge="Best Value · Lip-Sync",
        description="Natural facial expressions, head movement & crisp lip-sync from any portrait photo + voice.",
        durations_seconds=(5, 10, 15, 30),
    ),
    AvatarModelSpec(
        model="veed-fabric",
        name="VEED Fabric 1.0",
        provider="fal",
        fal_model_id="veed/fabric-1.0",
        price_usd_micros_per_second=80_000,  # $0.08 / sec @ 480p, $0.15 / sec @ 720p
        tier_badge="Fast · 480p / 720p",
        description="Turns selfies, spokespersons, product hosts or stylized portraits into talking videos.",
        supported_resolutions=("480p", "720p"),
        rates_by_resolution={
            "480p": 80_000,
            "720p": 150_000,
        },
        durations_seconds=(5, 10, 15, 30),
    ),
    AvatarModelSpec(
        model="kling-avatar-pro",
        name="Kling AI Avatar Pro",
        provider="fal",
        fal_model_id="fal-ai/kling-video/ai-avatar/v2/pro",
        price_usd_micros_per_second=115_000,  # $0.115 / sec
        tier_badge="Studio HD · Pro",
        description="Cinema-grade talking avatar with lifelike gestures, micro-expressions & studio lip-sync.",
        durations_seconds=(5, 10, 15, 30),
    ),
)

_AVATAR_MODELS_BY_KEY: dict[str, AvatarModelSpec] = {
    spec.model.lower(): spec for spec in AVATAR_MODEL_CATALOG
}
_AVATAR_MODELS_BY_FAL_ID: dict[str, AvatarModelSpec] = {
    spec.fal_model_id.lower(): spec for spec in AVATAR_MODEL_CATALOG
}


def list_avatar_models() -> list[AvatarModelSpec]:
    return list(AVATAR_MODEL_CATALOG)


def get_avatar_model(model: str) -> AvatarModelSpec | None:
    key = (model or "").strip().lower()
    if not key:
        return None
    return _AVATAR_MODELS_BY_KEY.get(key) or _AVATAR_MODELS_BY_FAL_ID.get(key)


def estimate_avatar_cost(
    spec: AvatarModelSpec,
    *,
    duration_seconds: int = 5,
    resolution: str | None = None,
    extra_tts_cost_usd_micros: int = 0,
    target_gross_margin: Decimal | None = None,
) -> AvatarCostEstimate:
    if duration_seconds not in spec.durations_seconds:
        allowed = ", ".join(f"{d}s" for d in spec.durations_seconds)
        raise ValueError(
            f"Unsupported duration {duration_seconds}s for {spec.name}. Choose from: {allowed}."
        )

    resolved_res: str | None = None
    rate_per_sec = spec.price_usd_micros_per_second
    if spec.supported_resolutions:
        req_res = (resolution or "").strip().lower()
        if req_res and req_res in spec.supported_resolutions:
            resolved_res = req_res
        else:
            resolved_res = spec.supported_resolutions[0]
        rate_per_sec = spec.rates_by_resolution.get(resolved_res, spec.price_usd_micros_per_second)

    margin = (
        target_gross_margin
        if target_gross_margin is not None
        else getattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))
    )
    if not isinstance(margin, Decimal):
        margin = Decimal(str(margin))
    if not (Decimal("0") <= margin < Decimal("1")):
        raise ValueError("Target gross margin must be between 0 and 1.")

    if rate_per_sec <= 0:
        raise ValueError(f"Invalid pricing for avatar model '{spec.model}'.")

    provider_cost_micros = (rate_per_sec * duration_seconds) + max(0, int(extra_tts_cost_usd_micros))
    provider_cost_usd = Decimal(provider_cost_micros) / Decimal("1000000")

    raw_customer_usd = provider_cost_usd / (Decimal("1") - margin)
    raw_credits = raw_customer_usd / DOLLARS_PER_CREDIT
    customer_credits = max(1, int(math.ceil(raw_credits)))
    charged_credits_micros = customer_credits * MICROCREDITS_PER_CREDIT

    customer_revenue_usd = Decimal(customer_credits) * DOLLARS_PER_CREDIT
    gross_margin_pct = float(
        ((customer_revenue_usd - provider_cost_usd) / customer_revenue_usd) * Decimal("100")
    )

    return AvatarCostEstimate(
        duration_seconds=duration_seconds,
        resolution=resolved_res,
        provider_cost_usd_micros=provider_cost_micros,
        customer_credits=customer_credits,
        charged_credits_micros=charged_credits_micros,
        gross_margin_pct=round(gross_margin_pct, 1),
    )
