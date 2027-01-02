from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from backend.config import settings
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.services.avatar_catalog import AvatarModelSpec

if settings.FAL_KEY:
    os.environ["FAL_KEY"] = settings.FAL_KEY

import fal_client


@dataclass(frozen=True)
class AvatarGenerationResult:
    output_path: str
    provider_request_id: str | None


# Minimal valid MP4 ftyp box bytes for local mock mode & tests
_MINIMAL_MP4_BYTES = (
    b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"
    b"\x00\x00\x00\x08free"
)


class MockAvatarProvider:
    """Zero-cost local mock talking avatar provider for dev & automated tests."""

    def generate(
        self,
        *,
        spec: AvatarModelSpec,
        image_path: str,
        audio_path: str,
        output_dir: Path,
        job_id: str,
        resolution: str | None = None,
    ) -> AvatarGenerationResult:
        if not Path(image_path).is_file():
            raise ValueError("Avatar portrait image file is missing.")
        if not Path(audio_path).is_file():
            raise ValueError("Avatar driving audio file is missing.")

        output_dir.mkdir(parents=True, exist_ok=True)
        dest = output_dir / f"{job_id}.mp4"
        dest.write_bytes(_MINIMAL_MP4_BYTES)
        return AvatarGenerationResult(
            output_path=str(dest),
            provider_request_id=f"mock-avt-{job_id}",
        )


def _normalize_portrait_image(image_path: str, output_dir: Path, job_id: str) -> str:
    """Re-encode portrait into a clean RGB PNG (>=512px min side, <=2048px max side).

    Prevents Kling AI Avatar / VEED Fabric `image_load_error` failures caused by
    CMYK JPEGs, progressive encoding, WebP/RGBA quirks, EXIF rotation, or small thumbnails.
    Uses Pillow when installed, falling back to ffmpeg (always present in production container).
    """
    normalized_path = output_dir / f"{job_id}_portrait.png"
    try:
        from PIL import Image, ImageOps  # type: ignore[import-not-found]

        with Image.open(image_path) as raw:
            img = ImageOps.exif_transpose(raw)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")

            w, h = img.size
            min_side = min(w, h)
            max_side = max(w, h)
            if min_side < 512:
                scale = 512.0 / max(1, min_side)
                img = img.resize(
                    (max(512, int(round(w * scale))), max(512, int(round(h * scale)))),
                    Image.Resampling.LANCZOS,
                )
            elif max_side > 2048:
                scale = 2048.0 / max_side
                img = img.resize(
                    (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                    Image.Resampling.LANCZOS,
                )

            img.save(normalized_path, format="PNG", optimize=True)
            return str(normalized_path)
    except Exception:
        pass

    # Zero-dependency fallback via ffmpeg (pre-installed in production Docker image)
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        try:
            vf = (
                "scale='if(lt(min(iw,ih),512),if(lt(iw,ih),512,-2),if(gt(max(iw,ih),2048),if(gt(iw,ih),2048,-2),iw))':"
                "'if(lt(min(iw,ih),512),if(lt(iw,ih),-2,512),if(gt(max(iw,ih),2048),if(gt(iw,ih),-2,2048),ih))',"
                "format=rgb24"
            )
            res = subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(image_path), "-vf", vf, "-frames:v", "1", str(normalized_path)],
                capture_output=True,
                timeout=30,
                check=False,
            )
            if res.returncode == 0 and normalized_path.is_file() and normalized_path.stat().st_size > 0:
                return str(normalized_path)
        except Exception:
            pass

    return image_path


class FalAvatarProvider:
    """Direct fal.ai talking-avatar provider (Kling AI Avatar V2 & VEED Fabric 1.0)."""

    def __init__(self) -> None:
        if not settings.FAL_KEY:
            raise VideoProviderError(
                "FAL_KEY is not configured. Add FAL_KEY to the .env file."
            )
        os.environ["FAL_KEY"] = settings.FAL_KEY

    @staticmethod
    def _extract_video_url(result: object) -> str | None:
        if not isinstance(result, dict):
            return None
        for key in ("video", "output"):
            val = result.get(key)
            if isinstance(val, dict) and val.get("url"):
                return str(val["url"])
            if isinstance(val, str) and val.startswith("http"):
                return val
        return None

    def generate(
        self,
        *,
        spec: AvatarModelSpec,
        image_path: str,
        audio_path: str,
        output_dir: Path,
        job_id: str,
        resolution: str | None = None,
    ) -> AvatarGenerationResult:
        os.environ["FAL_KEY"] = settings.FAL_KEY
        output_dir.mkdir(parents=True, exist_ok=True)

        provider_request_id: str | None = None

        def _capture_request_id(req_id: str) -> None:
            nonlocal provider_request_id
            provider_request_id = req_id

        try:
            normalized_image = _normalize_portrait_image(image_path, output_dir, job_id)
            image_url = fal_client.upload_file(normalized_image)
            audio_url = fal_client.upload_file(audio_path)

            arguments: dict = {
                "image_url": image_url,
                "audio_url": audio_url,
            }
            if spec.model == "veed-fabric" and resolution:
                arguments["resolution"] = resolution

            # Use submit + bounded status polling (max 10 minutes for Kling AI Avatar queues)
            # so a stalled upstream fal.ai job always times out cleanly and refunds credits.
            handle = fal_client.submit(spec.fal_model_id, arguments=arguments)
            provider_request_id = getattr(handle, "request_id", None)
            deadline = time.monotonic() + 600.0
            while True:
                status = handle.status(with_logs=False)
                if isinstance(status, fal_client.Completed):
                    break
                if time.monotonic() >= deadline:
                    raise VideoProviderTimeoutError(
                        "fal.ai avatar generation timed out after 10 minutes. Try VEED Fabric 1.0 for faster 45–90s results."
                    )
                time.sleep(3.0)
            result = handle.get()
        except VideoProviderError:
            raise
        except Exception as exc:
            message = str(exc)
            lowered = message.lower()
            if "quota" in lowered or "insufficient" in lowered or "exhausted" in lowered or "402" in lowered:
                raise VideoProviderQuotaError(f"fal.ai quota error: {message}") from exc
            if "timeout" in lowered or "timed out" in lowered:
                raise VideoProviderTimeoutError(f"fal.ai avatar timeout: {message}") from exc
            if "503" in lowered or "502" in lowered or "unavailable" in lowered:
                raise VideoProviderUnavailableError(f"fal.ai unavailable: {message}") from exc
            raise VideoProviderError(f"fal.ai avatar generation failed: {message}") from exc

        video_url = self._extract_video_url(result)
        if not video_url:
            raise VideoProviderError("fal.ai avatar generation completed, but no video URL was returned.")

        dest = output_dir / f"{job_id}.mp4"
        try:
            with urlopen(video_url, timeout=120) as resp:
                dest.write_bytes(resp.read())
        except (HTTPError, URLError, OSError) as exc:
            raise VideoProviderError(f"Failed to download generated avatar video: {exc}") from exc

        return AvatarGenerationResult(
            output_path=str(dest),
            provider_request_id=provider_request_id,
        )


def get_avatar_provider() -> FalAvatarProvider | MockAvatarProvider:
    if settings.VIDEO_PROVIDER.strip().lower() == "mock":
        return MockAvatarProvider()
    return FalAvatarProvider()
