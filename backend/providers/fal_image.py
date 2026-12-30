from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
import zlib

from backend.config import settings
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.services.image_catalog import (
    ImageModelSpec,
    RECRAFT_PRESET_SIZES,
)

if settings.FAL_KEY:
    os.environ["FAL_KEY"] = settings.FAL_KEY

import fal_client


@dataclass(frozen=True)
class ImageGenerationResult:
    output_paths: list[str]
    provider_request_id: str | None
    width: int
    height: int


def _minimal_png_bytes(width: int = 4, height: int = 4) -> bytes:
    """Create a valid minimal RGB PNG without external dependencies (for mock mode/tests)."""
    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        body = chunk_type + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw_rows = b"".join(b"\x00" + (b"\x70\x28\xf5" * width) for _ in range(height))
    idat = zlib.compress(raw_rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


class MockImageProvider:
    """Zero-cost local mock image provider for development & automated testing."""

    def generate(
        self,
        *,
        spec: ImageModelSpec,
        prompt: str,
        output_dir: Path,
        job_id: str,
        aspect_ratio: str,
        width: int,
        height: int,
        num_images: int = 1,
        negative_prompt: str | None = None,
    ) -> ImageGenerationResult:
        if not prompt or not prompt.strip():
            raise ValueError("Image prompt cannot be empty.")

        output_dir.mkdir(parents=True, exist_ok=True)
        png_bytes = _minimal_png_bytes(8, 8)
        paths: list[str] = []
        for idx in range(num_images):
            dest = output_dir / f"{job_id}_{idx}.png"
            dest.write_bytes(png_bytes)
            paths.append(str(dest))

        return ImageGenerationResult(
            output_paths=paths,
            provider_request_id=f"mock-img-{job_id}",
            width=width,
            height=height,
        )


class FalImageProvider:
    """Direct fal.ai text-to-image provider."""

    def __init__(self) -> None:
        if not settings.FAL_KEY:
            raise VideoProviderError(
                "FAL_KEY is not configured. Add FAL_KEY to the .env file."
            )
        os.environ["FAL_KEY"] = settings.FAL_KEY

    def generate(
        self,
        *,
        spec: ImageModelSpec,
        prompt: str,
        output_dir: Path,
        job_id: str,
        aspect_ratio: str,
        width: int,
        height: int,
        num_images: int = 1,
        negative_prompt: str | None = None,
    ) -> ImageGenerationResult:
        if not prompt or not prompt.strip():
            raise ValueError("Image prompt cannot be empty.")

        os.environ["FAL_KEY"] = settings.FAL_KEY
        output_dir.mkdir(parents=True, exist_ok=True)

        arguments: dict = {
            "prompt": prompt.strip(),
            "num_images": num_images,
        }

        if spec.uses_preset_image_size:
            arguments["image_size"] = RECRAFT_PRESET_SIZES.get(aspect_ratio, "square_hd")
        else:
            arguments["image_size"] = {"width": width, "height": height}
            arguments["output_format"] = "png"
            arguments["enable_safety_checker"] = True

        if spec.default_num_inference_steps is not None:
            arguments["num_inference_steps"] = spec.default_num_inference_steps

        if negative_prompt and negative_prompt.strip() and spec.supports_negative_prompt:
            arguments["negative_prompt"] = negative_prompt.strip()

        provider_request_id: str | None = None

        def _capture_request_id(req_id: str) -> None:
            nonlocal provider_request_id
            provider_request_id = req_id

        try:
            result = fal_client.subscribe(
                spec.fal_model_id,
                arguments=arguments,
                on_enqueue=_capture_request_id,
            )
        except Exception as exc:
            message = str(exc)
            lowered = message.lower()
            if "quota" in lowered or "insufficient" in lowered or "exhausted" in lowered or "402" in lowered:
                raise VideoProviderQuotaError(f"fal.ai quota error: {message}") from exc
            if "timeout" in lowered or "timed out" in lowered:
                raise VideoProviderTimeoutError(f"fal.ai image timeout: {message}") from exc
            if "503" in lowered or "502" in lowered or "unavailable" in lowered:
                raise VideoProviderUnavailableError(f"fal.ai unavailable: {message}") from exc
            raise VideoProviderError(f"fal.ai image generation failed: {message}") from exc

        images = result.get("images") if isinstance(result, dict) else None
        if not isinstance(images, list) or not images:
            raise VideoProviderError("fal.ai image generation completed, but no images were returned.")

        output_paths: list[str] = []
        actual_width = width
        actual_height = height

        for idx, item in enumerate(images):
            if not isinstance(item, dict) or not item.get("url"):
                continue
            url = str(item["url"])
            content_type = str(item.get("content_type") or "").lower()
            if "jpeg" in content_type or "jpg" in content_type or url.lower().endswith((".jpg", ".jpeg")):
                ext = ".jpg"
            elif "webp" in content_type or url.lower().endswith(".webp"):
                ext = ".webp"
            else:
                ext = ".png"

            if idx == 0:
                if isinstance(item.get("width"), int) and item["width"] > 0:
                    actual_width = item["width"]
                if isinstance(item.get("height"), int) and item["height"] > 0:
                    actual_height = item["height"]

            dest = output_dir / f"{job_id}_{idx}{ext}"
            try:
                with urlopen(url, timeout=60) as resp:
                    dest.write_bytes(resp.read())
            except (HTTPError, URLError, OSError) as exc:
                raise VideoProviderError(f"Failed to download generated image: {exc}") from exc

            output_paths.append(str(dest))

        if not output_paths:
            raise VideoProviderError("fal.ai returned image entries without downloadable URLs.")

        return ImageGenerationResult(
            output_paths=output_paths,
            provider_request_id=provider_request_id,
            width=actual_width,
            height=actual_height,
        )


def get_image_provider() -> FalImageProvider | MockImageProvider:
    if settings.VIDEO_PROVIDER.strip().lower() == "mock":
        return MockImageProvider()
    return FalImageProvider()
