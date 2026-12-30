from backend.database.connection import SessionLocal
from backend.database.repository import ModelPricingRepository
from backend.config import settings


FAL_PRICING = [
    {
        "id": "heygen_video_v2",
        "provider": "heygen",
        "model": "heygen",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 20000,
        "generation_mode": "text-to-video",
        "source": "https://docs.heygen.com/reference/create-an-avatar-video-v2",
        "pricing_parameters": {
            "rates": {
                "720p": 20000,
                "1080p": 30000,
            },
            "rate_basis": "USD 0.020/sec (720p), USD 0.030/sec (1080p) with native audio",
        },
    },
    {
        "id": "heygen_video_v2_image",
        "provider": "heygen",
        "model": "heygen",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 20000,
        "generation_mode": "image-to-video",
        "source": "https://docs.heygen.com/reference/create-an-avatar-video-v2",
        "pricing_parameters": {
            "rates": {
                "720p": 20000,
                "1080p": 30000,
            },
            "rate_basis": "USD 0.020/sec (720p), USD 0.030/sec (1080p) with native audio",
        },
    },
    # ---------------------------------------------------------
    # VIDEO MODELS
    # ---------------------------------------------------------

    {
        "id": "fal_wan_25",
        "provider": "fal",
        "model": "fal-ai/wan-25-preview/text-to-video",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 50000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/wan-25-preview/text-to-video/llms.txt",
        "pricing_parameters": {
            "rates": {
                "480p": 50000,
                "720p": 100000,
                "1080p": 150000,
            },
            "rate_basis": "USD per second by resolution",
        },
    },
    {
        "id": "fal_kling_25_turbo_pro",
        "provider": "fal",
        "model": "fal-ai/kling-video/v2.5-turbo/pro/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 70000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/kling-video/v2.5-turbo/pro/image-to-video/llms.txt",
    },
    {
        "id": "fal_veo_3",
        "provider": "fal",
        "model": "fal-ai/veo3/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 400000,
        "generation_mode": "image-to-video",
        "source": "Legacy configured rate; Veo 3.1 pricing is separate",
    },
    {
        "id": "fal_ovi_text",
        "provider": "fal",
        "model": "fal-ai/ovi",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "video",
        "billing_quantity": 1,
        "price_usd_micros": 200000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/ovi",
    },
    {
        "id": "fal_ovi",
        "provider": "fal",
        "model": "fal-ai/ovi/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "video",
        "billing_quantity": 1,
        "price_usd_micros": 200000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/ovi/image-to-video",
    },
    {
        "id": "fal_ltx_video_13b_text",
        "provider": "fal",
        "model": "fal-ai/ltx-2.3/text-to-video/fast",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 60000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/ltx-2.3/text-to-video/fast",
    },
    {
        "id": "fal_ltx_video_13b_image",
        "provider": "fal",
        "model": "fal-ai/ltx-2.3/image-to-video/fast",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 60000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/ltx-2.3/image-to-video/fast",
    },
    {
        "id": "fal_hailuo_02_standard_text",
        "provider": "fal",
        "model": "fal-ai/minimax/hailuo-02/standard/text-to-video",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 45000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/minimax/hailuo-02/standard/text-to-video",
    },
    {
        "id": "fal_hailuo_02_standard_image",
        "provider": "fal",
        "model": "fal-ai/minimax/hailuo-02/standard/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 45000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/minimax/hailuo-02/standard/image-to-video",
    },
    {
        "id": "fal_heygen_video_text",
        "provider": "fal",
        "model": "heygen/heygen-video/text-to-video",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 34000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/heygen/heygen-video/text-to-video",
    },
    {
        "id": "fal_flux_3_max_text",
        "provider": "fal",
        "model": "blackforestlabs/flux-3-max/text-to-video",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 170000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/blackforestlabs/flux-3-max/text-to-video",
        "pricing_parameters": {
            "rates": {
                "720p": 170000,
                "1080p": 290000,
            },
            "rate_basis": "USD 0.170/sec (720p), USD 0.290/sec (1080p) with native audio",
        },
    },

    {
        "id": "fal_seedance_25",
        "provider": "fal",
        "model": "bytedance/seedance-2.5/us/text-to-video",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "token",
        "billing_quantity": 1000,
        "price_usd_micros": 21400,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/bytedance/seedance-2.5/us/text-to-video",
        "pricing_parameters": {
            "rate_basis": "output_height * output_width * duration_seconds * 24 / 1024",
            "rate_description": "USD 0.0214 per 1000 tokens",
        },
    },
    {
        "id": "fal_seedance_25_image",
        "provider": "fal",
        "model": "bytedance/seedance-2.5/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "token",
        "billing_quantity": 1000,
        "price_usd_micros": 21400,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/bytedance/seedance-2.5/image-to-video",
        "pricing_parameters": {
            "rate_basis": "output_height * output_width * duration_seconds * 24 / 1024",
            "rate_description": "USD 0.0214 per 1000 tokens; input image is not billed",
        },
    },
    {
        "id": "fal_veo31_standard_text",
        "provider": "fal",
        "model": "fal-ai/veo3.1",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 200000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/veo3.1",
        "pricing_parameters": {
            "rates": {
                "720p:audio:false": 200000,
                "720p:audio:true": 400000,
                "1080p:audio:false": 200000,
                "1080p:audio:true": 400000,
                "4K:audio:false": 400000,
                "4K:audio:true": 600000,
            },
        },
    },
    {
        "id": "fal_veo31_standard_image",
        "provider": "fal",
        "model": "fal-ai/veo3.1/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 200000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/veo3.1",
        "pricing_parameters": {
            "rates": {
                "720p:audio:false": 200000,
                "720p:audio:true": 400000,
                "1080p:audio:false": 200000,
                "1080p:audio:true": 400000,
                "4K:audio:false": 400000,
                "4K:audio:true": 600000,
            },
        },
    },
    {
        "id": "fal_veo31_fast_text",
        "provider": "fal",
        "model": "fal-ai/veo3.1/fast",
        "input_type": "text",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 100000,
        "generation_mode": "text-to-video",
        "source": "https://fal.ai/models/fal-ai/veo3.1",
        "pricing_parameters": {
            "rates": {
                "720p:audio:false": 100000,
                "720p:audio:true": 150000,
                "1080p:audio:false": 100000,
                "1080p:audio:true": 150000,
                "4K:audio:false": 300000,
                "4K:audio:true": 350000,
            },
        },
    },
    {
        "id": "fal_veo31_fast_image",
        "provider": "fal",
        "model": "fal-ai/veo3.1/fast/image-to-video",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 100000,
        "generation_mode": "image-to-video",
        "source": "https://fal.ai/models/fal-ai/veo3.1",
        "pricing_parameters": {
            "rates": {
                "720p:audio:false": 100000,
                "720p:audio:true": 150000,
                "1080p:audio:false": 100000,
                "1080p:audio:true": 150000,
                "4K:audio:false": 300000,
                "4K:audio:true": 350000,
            },
        },
    },

    # ---------------------------------------------------------
    # IMAGE MODELS
    # ---------------------------------------------------------

    {
        "id": "fal_seedream_v4",
        "provider": "fal",
        "model": "fal-ai/bytedance/seedream/v4/text-to-image",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "image",
        "billing_quantity": 1,
        "price_usd_micros": 30000,
    },
    {
        "id": "fal_flux_kontext_pro",
        "provider": "fal",
        "model": "fal-ai/flux-pro/kontext",
        "input_type": "image",
        "output_type": "image",
        "billing_unit": "image",
        "billing_quantity": 1,
        "price_usd_micros": 40000,
    },
    {
        "id": "fal_nanobanana",
        "provider": "fal",
        "model": "fal-ai/nano-banana",
        "input_type": "image",
        "output_type": "image",
        "billing_unit": "image",
        "billing_quantity": 1,
        "price_usd_micros": 39800,
    },
    {
        "id": "fal_qwen_image",
        "provider": "fal",
        "model": "fal-ai/qwen-image",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "megapixel",
        "billing_quantity": 1,
        "price_usd_micros": 20000,
    },
    {
        "id": "fal_flux_schnell_image",
        "provider": "fal",
        "model": "fal-ai/flux/schnell",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "megapixel",
        "billing_quantity": 1,
        "price_usd_micros": 3000,
        "generation_mode": "text-to-image",
        "source": "https://fal.ai/models/fal-ai/flux/schnell",
    },
    {
        "id": "fal_z_image_turbo_image",
        "provider": "fal",
        "model": "fal-ai/z-image/turbo",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "megapixel",
        "billing_quantity": 1,
        "price_usd_micros": 5000,
        "generation_mode": "text-to-image",
        "source": "https://fal.ai/models/fal-ai/z-image/turbo",
    },
    {
        "id": "fal_flux_dev_image",
        "provider": "fal",
        "model": "fal-ai/flux/dev",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "megapixel",
        "billing_quantity": 1,
        "price_usd_micros": 25000,
        "generation_mode": "text-to-image",
        "source": "https://fal.ai/models/fal-ai/flux/dev",
    },
    {
        "id": "fal_recraft_v3_image",
        "provider": "fal",
        "model": "fal-ai/recraft/v3/text-to-image",
        "input_type": "text",
        "output_type": "image",
        "billing_unit": "image",
        "billing_quantity": 1,
        "price_usd_micros": 40000,
        "generation_mode": "text-to-image",
        "source": "https://fal.ai/models/fal-ai/recraft/v3/text-to-image",
    },

    # ---------------------------------------------------------
    # AUDIO & MUSIC MODELS
    # ---------------------------------------------------------

    {
        "id": "fal_ace_step_music",
        "provider": "fal",
        "model": "fal-ai/ace-step/prompt-to-audio",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 200,
        "generation_mode": "text-to-audio",
        "source": "https://fal.ai/models/fal-ai/ace-step/prompt-to-audio",
    },
    {
        "id": "fal_mmaudio_v2_sfx",
        "provider": "fal",
        "model": "fal-ai/mmaudio-v2/text-to-audio",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 1000,
        "generation_mode": "text-to-audio",
        "source": "https://fal.ai/models/fal-ai/mmaudio-v2/text-to-audio",
    },
    {
        "id": "fal_elevenlabs_sfx_v2",
        "provider": "fal",
        "model": "fal-ai/elevenlabs/sound-effects/v2",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 2000,
        "generation_mode": "text-to-audio",
        "source": "https://fal.ai/models/fal-ai/elevenlabs/sound-effects/v2",
    },
    {
        "id": "fal_minimax_music_v2",
        "provider": "fal",
        "model": "fal-ai/minimax-music/v2",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "track",
        "billing_quantity": 1,
        "price_usd_micros": 35000,
        "generation_mode": "text-to-audio",
        "source": "https://fal.ai/models/fal-ai/minimax-music/v2",
    },
    {
        "id": "fal_ace_step_lyrics_music",
        "provider": "fal",
        "model": "fal-ai/ace-step",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 200,
        "generation_mode": "text-to-audio",
        "source": "https://fal.ai/models/fal-ai/ace-step",
    },
    {
        "id": "fal_kokoro_hindi_tts",
        "provider": "fal",
        "model": "fal-ai/kokoro/hindi",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "1k_chars",
        "billing_quantity": 1,
        "price_usd_micros": 20000,
        "generation_mode": "text-to-speech",
        "source": "https://fal.ai/models/fal-ai/kokoro/hindi",
    },
    {
        "id": "fal_elevenlabs_turbo_v25_tts",
        "provider": "fal",
        "model": "fal-ai/elevenlabs/tts/turbo-v2.5",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "1k_chars",
        "billing_quantity": 1,
        "price_usd_micros": 50000,
        "generation_mode": "text-to-speech",
        "source": "https://fal.ai/models/fal-ai/elevenlabs/tts/turbo-v2.5",
    },
    {
        "id": "fal_elevenlabs_v3_tts",
        "provider": "fal",
        "model": "fal-ai/elevenlabs/tts/eleven-v3",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "1k_chars",
        "billing_quantity": 1,
        "price_usd_micros": 100000,
        "generation_mode": "text-to-speech",
        "source": "https://fal.ai/models/fal-ai/elevenlabs/tts/eleven-v3",
    },
    {
        "id": "sarvam_bulbul_v3_tts",
        "provider": "sarvam",
        "model": "bulbul:v3",
        "input_type": "text",
        "output_type": "audio",
        "billing_unit": "1k_chars",
        "billing_quantity": 1,
        "price_usd_micros": 24000,
        "generation_mode": "text-to-speech",
        "source": "https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert",
    },

    # ---------------------------------------------------------
    # AVATAR VIDEO MODELS
    # ---------------------------------------------------------

    {
        "id": "fal_kling_avatar_v2_standard",
        "provider": "fal",
        "model": "fal-ai/kling-video/ai-avatar/v2/standard",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 56200,
        "generation_mode": "avatar-video",
        "source": "https://fal.ai/models/fal-ai/kling-video/ai-avatar/v2/standard",
    },
    {
        "id": "fal_veed_fabric_10",
        "provider": "fal",
        "model": "veed/fabric-1.0",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 80000,
        "generation_mode": "avatar-video",
        "source": "https://fal.ai/models/veed/fabric-1.0",
        "pricing_parameters": {
            "rates": {
                "480p": 80000,
                "720p": 150000,
            },
        },
    },
    {
        "id": "fal_kling_avatar_v2_pro",
        "provider": "fal",
        "model": "fal-ai/kling-video/ai-avatar/v2/pro",
        "input_type": "image",
        "output_type": "video",
        "billing_unit": "second",
        "billing_quantity": 1,
        "price_usd_micros": 115000,
        "generation_mode": "avatar-video",
        "source": "https://fal.ai/models/fal-ai/kling-video/ai-avatar/v2/pro",
    },
]


def seed_fal_pricing():
    """
    Insert Fal model pricing if it does not already exist.

    The operation is idempotent:
    running it multiple times will not create duplicates.
    """

    db = SessionLocal()

    try:
        repository = ModelPricingRepository(db)

        created_count = 0
        existing_count = 0
        updated_count = 0

        for item in FAL_PRICING:

            existing = repository.get_by_id(
                item["id"]
            )

            if existing is not None:
                if item["id"] in {
                    "fal_wan_25",
                    "fal_kling_25_turbo_pro",
                    "fal_ovi",
                    "fal_ovi_text",
                    "fal_heygen_video_text",
                    "fal_flux_3_max_text",
                    "fal_seedance_25",
                    "fal_veo31_fast_text",
                    "fal_ltx_video_13b_text",
                    "fal_ltx_video_13b_image",
                    "fal_hailuo_02_standard_text",
                    "fal_hailuo_02_standard_image",
                }:
                    updates = {
                        "model": item["model"],
                        "price_usd_micros": item["price_usd_micros"],
                        "source": item["source"],
                        "pricing_parameters": item.get(
                            "pricing_parameters", {}
                        ),
                        "is_active": True,
                    }
                    if any(
                        getattr(existing, key) != value
                        for key, value in updates.items()
                    ):
                        repository.update(item["id"], **updates)
                        updated_count += 1
                    else:
                        existing_count += 1
                else:
                    existing_count += 1
                continue

            repository.create(
                pricing_id=item["id"],
                provider=item["provider"],
                model=item["model"],
                input_type=item["input_type"],
                output_type=item["output_type"],
                billing_unit=item["billing_unit"],
                billing_quantity=item["billing_quantity"],
                price_usd_micros=item["price_usd_micros"],
                generation_mode=item.get(
                    "generation_mode",
                    f"{item['input_type']}-to-{item['output_type']}",
                ),
                source=item.get("source", "Existing configured pricing"),
                pricing_parameters=item.get("pricing_parameters", {}),
            )

            created_count += 1

        print(
            f"Fal pricing created: {created_count}"
        )

        print(
            f"Verified video pricing updated: {updated_count}"
        )

        print(
            f"Fal pricing already existed: "
            f"{existing_count}"
        )

    finally:
        db.close()


def update_verified_fal_video_pricing():
    """Update only the existing WAN and Kling pricing records."""
    pricing_by_id = {
        item["id"]: item
        for item in FAL_PRICING
        if item["id"] in {"fal_wan_25", "fal_kling_25_turbo_pro"}
    }
    db = SessionLocal()

    try:
        repository = ModelPricingRepository(db)
        updated_count = 0
        for pricing_id, item in pricing_by_id.items():
            existing = repository.get_by_id(pricing_id)
            if existing is None:
                raise ValueError(
                    f"Expected existing pricing record is missing: {pricing_id}"
                )

            updates = {
                "price_usd_micros": item["price_usd_micros"],
                "source": item["source"],
                "pricing_parameters": item.get("pricing_parameters", {}),
                "is_active": True,
            }
            if any(
                getattr(existing, key) != value
                for key, value in updates.items()
            ):
                repository.update(pricing_id, **updates)
                updated_count += 1

        return updated_count
    finally:
        db.close()


if __name__ == "__main__":
    seed_fal_pricing()