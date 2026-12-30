from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math

from backend.config import settings
from backend.services.credit_service import DOLLARS_PER_CREDIT, MICROCREDITS_PER_CREDIT


SUPPORTED_ASPECT_RATIOS: tuple[str, ...] = ("1:1", "16:9", "9:16", "4:3", "3:4")
SUPPORTED_QUALITY_TIERS: tuple[str, ...] = ("standard", "hd")
SUPPORTED_IMAGE_COUNTS: tuple[int, ...] = (1, 2, 4)

# Dimensions chosen to be divisible by 32/64 and stay strictly within 1 MP (standard)
# or 2 MP (hd) so megapixel-billed fal.ai endpoints never spill into the next MP tier.
IMAGE_DIMENSIONS: dict[str, dict[str, tuple[int, int]]] = {
    "standard": {
        "1:1": (960, 960),     # 0.92 MP -> 1 MP billed
        "16:9": (1280, 720),   # 0.92 MP -> 1 MP billed
        "9:16": (720, 1280),   # 0.92 MP -> 1 MP billed
        "4:3": (1152, 864),    # 0.995 MP -> 1 MP billed
        "3:4": (864, 1152),    # 0.995 MP -> 1 MP billed
    },
    "hd": {
        "1:1": (1408, 1408),   # 1.98 MP -> 2 MP billed
        "16:9": (1792, 1024),  # 1.84 MP -> 2 MP billed
        "9:16": (1024, 1792),  # 1.84 MP -> 2 MP billed
        "4:3": (1536, 1152),   # 1.77 MP -> 2 MP billed
        "3:4": (1152, 1536),   # 1.77 MP -> 2 MP billed
    },
}

RECRAFT_PRESET_SIZES: dict[str, str] = {
    "1:1": "square_hd",
    "16:9": "landscape_16_9",
    "9:16": "portrait_16_9",
    "4:3": "landscape_4_3",
    "3:4": "portrait_4_3",
}


@dataclass(frozen=True)
class ImageModelSpec:
    model: str
    name: str
    provider: str
    fal_model_id: str
    billing_unit: str  # "megapixel" | "image"
    price_usd_micros: int
    tier_badge: str
    description: str
    supported_aspect_ratios: tuple[str, ...] = SUPPORTED_ASPECT_RATIOS
    supported_quality_tiers: tuple[str, ...] = SUPPORTED_QUALITY_TIERS
    max_num_images: int = 4
    supports_negative_prompt: bool = False
    default_num_inference_steps: int | None = None
    uses_preset_image_size: bool = False


@dataclass(frozen=True)
class ImageCostEstimate:
    width: int
    height: int
    megapixels: int
    provider_cost_usd_micros: int
    customer_credits: int
    charged_credits_micros: int
    gross_margin_pct: float


# Curated lineup of the most cost-effective, high-margin image models on fal.ai
# Ordered in ascending customer credit cost.
IMAGE_MODEL_CATALOG: tuple[ImageModelSpec, ...] = (
    ImageModelSpec(
        model="flux-schnell",
        name="FLUX.1 Schnell",
        provider="fal",
        fal_model_id="fal-ai/flux/schnell",
        billing_unit="megapixel",
        price_usd_micros=3_000,  # $0.003 / MP
        tier_badge="Fastest · Budget",
        description="Ultra-fast 4-step generation for rapid drafts, storyboards, and high-volume ideation.",
        default_num_inference_steps=4,
    ),
    ImageModelSpec(
        model="z-image-turbo",
        name="Z-Image Turbo",
        provider="fal",
        fal_model_id="fal-ai/z-image/turbo",
        billing_unit="megapixel",
        price_usd_micros=5_000,  # $0.005 / MP
        tier_badge="Best Value",
        description="Fast 6B turbo architecture with crisp photorealism at ultra-low cost.",
        default_num_inference_steps=8,
    ),
    ImageModelSpec(
        model="flux-dev",
        name="FLUX.1 Dev",
        provider="fal",
        fal_model_id="fal-ai/flux/dev",
        billing_unit="megapixel",
        price_usd_micros=25_000,  # $0.025 / MP
        tier_badge="Studio Quality",
        description="High-fidelity photorealistic and cinematic detail with strong prompt adherence.",
        default_num_inference_steps=28,
    ),
    ImageModelSpec(
        model="recraft-v3",
        name="Recraft V3",
        provider="fal",
        fal_model_id="fal-ai/recraft/v3/text-to-image",
        billing_unit="image",
        price_usd_micros=40_000,  # $0.040 / image flat
        tier_badge="Brand & Typography",
        description="Best-in-class text rendering, posters, logos, and D2C product ad creatives.",
        supported_quality_tiers=("standard",),
        uses_preset_image_size=True,
    ),
)

_IMAGE_MODELS_BY_KEY: dict[str, ImageModelSpec] = {
    spec.model.lower(): spec for spec in IMAGE_MODEL_CATALOG
}
_IMAGE_MODELS_BY_FAL_ID: dict[str, ImageModelSpec] = {
    spec.fal_model_id.lower(): spec for spec in IMAGE_MODEL_CATALOG
}


def list_image_models() -> list[ImageModelSpec]:
    return list(IMAGE_MODEL_CATALOG)


def get_image_model(model: str) -> ImageModelSpec | None:
    key = (model or "").strip().lower()
    if not key:
        return None
    return _IMAGE_MODELS_BY_KEY.get(key) or _IMAGE_MODELS_BY_FAL_ID.get(key)


def resolve_dimensions(aspect_ratio: str, quality_tier: str) -> tuple[int, int]:
    clean_tier = (quality_tier or "standard").strip().lower()
    if clean_tier not in IMAGE_DIMENSIONS:
        raise ValueError(
            f"Unsupported quality tier '{quality_tier}'. Choose from: {', '.join(SUPPORTED_QUALITY_TIERS)}."
        )
    clean_ar = (aspect_ratio or "1:1").strip()
    dims = IMAGE_DIMENSIONS[clean_tier].get(clean_ar)
    if dims is None:
        raise ValueError(
            f"Unsupported aspect ratio '{aspect_ratio}'. Choose from: {', '.join(SUPPORTED_ASPECT_RATIOS)}."
        )
    return dims


def estimate_image_cost(
    spec: ImageModelSpec,
    *,
    aspect_ratio: str = "1:1",
    quality_tier: str = "standard",
    num_images: int = 1,
    target_gross_margin: Decimal | None = None,
) -> ImageCostEstimate:
    if num_images < 1 or num_images > spec.max_num_images:
        raise ValueError(f"num_images must be between 1 and {spec.max_num_images}.")

    effective_tier = quality_tier if quality_tier in spec.supported_quality_tiers else spec.supported_quality_tiers[0]
    width, height = resolve_dimensions(aspect_ratio, effective_tier)
    megapixels = max(1, math.ceil((width * height) / 1_000_000))

    margin = (
        target_gross_margin
        if target_gross_margin is not None
        else getattr(settings, "TARGET_GROSS_MARGIN", Decimal("0.50"))
    )
    if not isinstance(margin, Decimal):
        margin = Decimal(str(margin))
    if not (Decimal("0") <= margin < Decimal("1")):
        raise ValueError("Target gross margin must be between 0 and 1.")

    if spec.price_usd_micros <= 0:
        raise ValueError(f"Invalid pricing for image model '{spec.model}'.")

    units_per_image = megapixels if spec.billing_unit == "megapixel" else 1
    provider_cost_micros = spec.price_usd_micros * units_per_image * num_images
    provider_cost_usd = Decimal(provider_cost_micros) / Decimal("1000000")

    raw_customer_usd = provider_cost_usd / (Decimal("1") - margin)
    raw_credits = raw_customer_usd / DOLLARS_PER_CREDIT
    # Whole-credit ceiling with a 1 credit/image minimum protects gross margin.
    customer_credits = max(num_images, int(math.ceil(raw_credits)))
    charged_credits_micros = customer_credits * MICROCREDITS_PER_CREDIT

    customer_revenue_usd = Decimal(customer_credits) * DOLLARS_PER_CREDIT
    gross_margin_pct = float(
        ((customer_revenue_usd - provider_cost_usd) / customer_revenue_usd) * Decimal("100")
    )

    return ImageCostEstimate(
        width=width,
        height=height,
        megapixels=megapixels,
        provider_cost_usd_micros=provider_cost_micros,
        customer_credits=customer_credits,
        charged_credits_micros=charged_credits_micros,
        gross_margin_pct=round(gross_margin_pct, 1),
    )
