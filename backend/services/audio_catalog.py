from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import math

from backend.config import settings
from backend.services.credit_service import DOLLARS_PER_CREDIT, MICROCREDITS_PER_CREDIT


SUPPORTED_AUDIO_CATEGORIES: tuple[str, ...] = ("music", "voice", "sfx")

INDIAN_LANGUAGE_OPTIONS: tuple[dict[str, str], ...] = (
    {"code": "hi", "label": "Hindi (हिन्दी)"},
    {"code": "or", "label": "Odia (ଓଡ଼ିଆ)"},
    {"code": "ta", "label": "Tamil (தமிழ்)"},
    {"code": "te", "label": "Telugu (తెలుగు)"},
    {"code": "bn", "label": "Bengali (বাংলা)"},
    {"code": "mr", "label": "Marathi (मराठी)"},
    {"code": "gu", "label": "Gujarati (ગુજરાતી)"},
    {"code": "kn", "label": "Kannada (ಕನ್ನಡ)"},
    {"code": "ml", "label": "Malayalam (മലയാളം)"},
    {"code": "pa", "label": "Punjabi (ਪੰਜਾਬੀ)"},
    {"code": "ur", "label": "Urdu (اردو)"},
    {"code": "en", "label": "English (India)"},
)

SARVAM_INDIC_VOICES: tuple[dict[str, str], ...] = (
    {"id": "shubh", "label": "Shubh (Natural Indic Male)"},
    {"id": "anushka", "label": "Anushka (Warm Indic Female)"},
    {"id": "manisha", "label": "Manisha (Clear Narration Female)"},
    {"id": "vidya", "label": "Vidya (Studio Female)"},
    {"id": "abhilash", "label": "Abhilash (Deep Documentary Male)"},
    {"id": "karun", "label": "Karun (Conversational Male)"},
)

KOKORO_HINDI_VOICES: tuple[dict[str, str], ...] = (
    {"id": "hf_alpha", "label": "Ananya (Hindi Female · Alpha)"},
    {"id": "hf_beta", "label": "Kavya (Hindi Female · Beta)"},
    {"id": "hm_omega", "label": "Aarav (Hindi Male · Omega)"},
    {"id": "hm_psi", "label": "Rohan (Hindi Male · Psi)"},
)

ELEVENLABS_MULTILINGUAL_VOICES: tuple[dict[str, str], ...] = (
    {"id": "Aria", "label": "Aria (Expressive Female)"},
    {"id": "Sarah", "label": "Sarah (Warm Narration Female)"},
    {"id": "Roger", "label": "Roger (Confident Male)"},
    {"id": "Charlie", "label": "Charlie (Natural Conversational Male)"},
    {"id": "George", "label": "George (Deep Documentary Male)"},
    {"id": "Alice", "label": "Alice (Clear Studio Female)"},
)


@dataclass(frozen=True)
class AudioModelSpec:
    model: str
    name: str
    provider: str
    fal_model_id: str
    category: str  # "music" | "voice" | "sfx"
    billing_unit: str  # "second" | "track" | "1k_chars"
    price_usd_micros: int
    tier_badge: str
    description: str
    durations_seconds: tuple[int, ...] = (30,)
    supports_instrumental: bool = False
    supports_lyrics: bool = False
    requires_lyrics: bool = False
    supports_loop: bool = False
    supported_languages: tuple[str, ...] = ()
    voices: tuple[dict[str, str], ...] = ()
    default_voice: str | None = None


@dataclass(frozen=True)
class AudioCostEstimate:
    duration_seconds: int
    provider_cost_usd_micros: int
    customer_credits: int
    charged_credits_micros: int
    gross_margin_pct: float


# Curated lineup of high-quality, ultra-affordable audio, voice & music models on fal.ai
# Includes dedicated Indian-language music & TTS models (Hindi, Tamil, Telugu, Bengali, Marathi, etc.).
AUDIO_MODEL_CATALOG: tuple[AudioModelSpec, ...] = (
    AudioModelSpec(
        model="ace-step",
        name="ACE-Step Music",
        provider="fal",
        fal_model_id="fal-ai/ace-step/prompt-to-audio",
        category="music",
        billing_unit="second",
        price_usd_micros=200,  # $0.0002 / second
        tier_badge="Best Value · Music",
        description="Ultra-affordable BGM, lo-fi, Bollywood, Odissi & regional fusion instrumentals up to 2 minutes.",
        durations_seconds=(15, 30, 60, 120),
        supports_instrumental=True,
        supported_languages=("hi", "or", "pa", "ta", "te", "bn", "mr", "en"),
    ),
    AudioModelSpec(
        model="ace-step-lyrics",
        name="ACE-Step Indian Songs",
        provider="fal",
        fal_model_id="fal-ai/ace-step",
        category="music",
        billing_unit="second",
        price_usd_micros=200,  # $0.0002 / second
        tier_badge="Indian & Odia Lyrics",
        description="Sing custom Odia, Hindi, Sambalpuri, Punjabi, Tamil, Telugu, Bengali or Hinglish lyrics with regional music tags.",
        durations_seconds=(30, 60, 120),
        supports_lyrics=True,
        requires_lyrics=True,
        supported_languages=("hi", "or", "pa", "ta", "te", "bn", "mr", "gu", "kn", "ml", "ur", "en"),
    ),
    AudioModelSpec(
        model="kokoro-hindi",
        name="Kokoro Hindi Voice",
        provider="fal",
        fal_model_id="fal-ai/kokoro/hindi",
        category="voice",
        billing_unit="1k_chars",
        price_usd_micros=20_000,  # $0.02 / 1,000 characters
        tier_badge="Hindi TTS · Ultra-Cheap",
        description="Native, expressive Hindi (हिन्दी) voiceover for reels, YouTube & explainers at ultra-low cost.",
        durations_seconds=(15,),
        supported_languages=("hi",),
        voices=KOKORO_HINDI_VOICES,
        default_voice="hf_alpha",
    ),
    AudioModelSpec(
        model="sarvam-bulbul",
        name="Sarvam Bulbul V3 (Native Odia & Indic)",
        provider="sarvam",
        fal_model_id="bulbul:v3",
        category="voice",
        billing_unit="1k_chars",
        price_usd_micros=24_000,  # ~₹2 / 1,000 chars (~$0.024 / 1k chars)
        tier_badge="Native Odia · Best Value",
        description="India-first native Odia (ଓଡ଼ିଆ) & 10 Indian languages TTS with natural regional accent and code-switching.",
        durations_seconds=(15,),
        supported_languages=("or", "hi", "ta", "te", "bn", "mr", "gu", "kn", "ml", "pa", "en"),
        voices=SARVAM_INDIC_VOICES,
        default_voice="shubh",
    ),
    AudioModelSpec(
        model="elevenlabs-indian-tts",
        name="ElevenLabs Indian Voice",
        provider="fal",
        fal_model_id="fal-ai/elevenlabs/tts/turbo-v2.5",
        category="voice",
        billing_unit="1k_chars",
        price_usd_micros=50_000,  # $0.05 / 1,000 characters
        tier_badge="10 Indian Languages",
        description="Fast studio voiceover in Hindi, Tamil, Telugu, Bengali, Marathi, Gujarati, Kannada, Malayalam & Punjabi.",
        durations_seconds=(15,),
        supported_languages=("hi", "ta", "te", "bn", "mr", "gu", "kn", "ml", "pa", "ur", "en"),
        voices=ELEVENLABS_MULTILINGUAL_VOICES,
        default_voice="Aria",
    ),
    AudioModelSpec(
        model="elevenlabs-v3-indic",
        name="ElevenLabs V3 (Odia & 11 Indian Languages)",
        provider="fal",
        fal_model_id="fal-ai/elevenlabs/tts/eleven-v3",
        category="voice",
        billing_unit="1k_chars",
        price_usd_micros=100_000,  # $0.10 / 1,000 characters
        tier_badge="Native Odia · Studio V3",
        description="Expressive ElevenLabs V3 supporting native Odia (ଓଡ଼ିଆ) & 11 Indian languages with emotional inflection.",
        durations_seconds=(15,),
        supported_languages=("or", "hi", "ta", "te", "bn", "mr", "gu", "kn", "ml", "pa", "ur", "en"),
        voices=ELEVENLABS_MULTILINGUAL_VOICES,
        default_voice="Aria",
    ),
    AudioModelSpec(
        model="mmaudio-v2",
        name="MMAudio V2",
        provider="fal",
        fal_model_id="fal-ai/mmaudio-v2/text-to-audio",
        category="sfx",
        billing_unit="second",
        price_usd_micros=1_000,  # $0.001 / second
        tier_badge="Budget · SFX",
        description="Fast, realistic sound effects, foley, and ambient soundscapes for video scenes.",
        durations_seconds=(5, 10, 15),
    ),
    AudioModelSpec(
        model="elevenlabs-sfx",
        name="ElevenLabs SFX V2",
        provider="fal",
        fal_model_id="fal-ai/elevenlabs/sound-effects/v2",
        category="sfx",
        billing_unit="second",
        price_usd_micros=2_000,  # $0.002 / second
        tier_badge="Studio · SFX",
        description="Cinema-grade sound effects and seamless ambient loops powered by ElevenLabs.",
        durations_seconds=(5, 10, 15, 22),
        supports_loop=True,
    ),
    AudioModelSpec(
        model="minimax-music",
        name="MiniMax Music",
        provider="fal",
        fal_model_id="fal-ai/minimax-music/v2",
        category="music",
        billing_unit="track",
        price_usd_micros=35_000,  # $0.035 / track flat
        tier_badge="Studio Vocals & Lyrics",
        description="Radio-ready full songs with rich vocals & instrumentation (supports Hindi, regional & English lyrics).",
        durations_seconds=(60,),
        supports_lyrics=True,
        requires_lyrics=True,
        supported_languages=("hi", "or", "pa", "ta", "te", "bn", "mr", "en"),
    ),
)

_AUDIO_MODELS_BY_KEY: dict[str, AudioModelSpec] = {
    spec.model.lower(): spec for spec in AUDIO_MODEL_CATALOG
}
_AUDIO_MODELS_BY_FAL_ID: dict[str, AudioModelSpec] = {
    spec.fal_model_id.lower(): spec for spec in AUDIO_MODEL_CATALOG
}


def list_audio_models(category: str | None = None) -> list[AudioModelSpec]:
    clean_cat = (category or "").strip().lower()
    if not clean_cat or clean_cat == "all":
        return list(AUDIO_MODEL_CATALOG)
    return [spec for spec in AUDIO_MODEL_CATALOG if spec.category == clean_cat]


def get_audio_model(model: str) -> AudioModelSpec | None:
    key = (model or "").strip().lower()
    if not key:
        return None
    return _AUDIO_MODELS_BY_KEY.get(key) or _AUDIO_MODELS_BY_FAL_ID.get(key)


def estimate_audio_cost(
    spec: AudioModelSpec,
    *,
    duration_seconds: int | None = None,
    text_length: int | None = None,
    target_gross_margin: Decimal | None = None,
) -> AudioCostEstimate:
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
        raise ValueError(f"Invalid pricing for audio model '{spec.model}'.")

    if spec.billing_unit == "1k_chars":
        chars = max(1, int(text_length if text_length is not None else 250))
        resolved_duration = max(1, int(math.ceil(chars / 15)))
        provider_cost_micros = int(
            math.ceil((Decimal(spec.price_usd_micros) * Decimal(chars)) / Decimal("1000"))
        )
    else:
        resolved_duration = (
            duration_seconds
            if duration_seconds is not None
            else spec.durations_seconds[0]
        )
        if resolved_duration not in spec.durations_seconds:
            allowed = ", ".join(f"{d}s" for d in spec.durations_seconds)
            raise ValueError(
                f"Unsupported duration {resolved_duration}s for {spec.name}. Choose from: {allowed}."
            )
        billing_units = resolved_duration if spec.billing_unit == "second" else 1
        provider_cost_micros = spec.price_usd_micros * billing_units

    provider_cost_usd = Decimal(provider_cost_micros) / Decimal("1000000")
    raw_customer_usd = provider_cost_usd / (Decimal("1") - margin)
    raw_credits = raw_customer_usd / DOLLARS_PER_CREDIT
    # Whole-credit ceiling with a 1-credit minimum floor protects gross margin.
    customer_credits = max(1, int(math.ceil(raw_credits)))
    charged_credits_micros = customer_credits * MICROCREDITS_PER_CREDIT

    customer_revenue_usd = Decimal(customer_credits) * DOLLARS_PER_CREDIT
    gross_margin_pct = float(
        ((customer_revenue_usd - provider_cost_usd) / customer_revenue_usd) * Decimal("100")
    )

    return AudioCostEstimate(
        duration_seconds=resolved_duration,
        provider_cost_usd_micros=provider_cost_micros,
        customer_credits=customer_credits,
        charged_credits_micros=charged_credits_micros,
        gross_margin_pct=round(gross_margin_pct, 1),
    )
