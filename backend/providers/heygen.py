from collections.abc import Callable
import logging
from pathlib import Path
import time
from typing import Optional

import requests

from backend.config import settings
from backend.providers.base import VideoProvider
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.providers.model import VideoModel

logger = logging.getLogger(__name__)


class HeyGenVideoProvider(VideoProvider):
    """
    HeyGen video generation provider.

    Implements official HeyGen API v2 contracts:
    - POST /v2/video/generate
    - GET /v1/video_status.get
    """

    def __init__(
        self,
        model: VideoModel,
        *,
        poll_interval: float = 3.0,
        timeout_seconds: float = 600.0,
    ):
        self.model = model
        self.poll_interval = poll_interval
        self.timeout_seconds = timeout_seconds
        self.api_url = settings.HEYGEN_API_URL.rstrip("/")
        self.api_key = settings.HEYGEN_API_KEY

    def _get_headers(self) -> dict[str, str]:
        if not self.api_key:
            raise VideoProviderUnavailableError(
                "HEYGEN_API_KEY is not configured."
            )
        return {
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _build_request_payload(
        self,
        prompt: str,
        duration_seconds: float | None,
        image_path: str | None,
        generation_settings: dict | None,
    ) -> dict:
        settings_dict = generation_settings or {}
        aspect_ratio = settings_dict.get("aspect_ratio", "16:9")
        resolution = settings_dict.get("resolution", "720p")

        if resolution == "1080p":
            dimension = (
                {"width": 1080, "height": 1920}
                if aspect_ratio == "9:16"
                else {"width": 1920, "height": 1080}
            )
        else:
            dimension = (
                {"width": 720, "height": 1280}
                if aspect_ratio == "9:16"
                else {"width": 1280, "height": 720}
            )

        character_config: dict[str, object] = {
            "type": "avatar",
            "avatar_id": settings_dict.get(
                "avatar_id", "Daisy-inskirt-20220818"
            ),
            "avatar_style": settings_dict.get("avatar_style", "normal"),
        }

        if image_path is not None:
            character_config["type"] = "talking_photo"
            if settings_dict.get("talking_photo_id"):
                character_config["talking_photo_id"] = settings_dict[
                    "talking_photo_id"
                ]
            elif settings_dict.get("talking_photo_url"):
                character_config["talking_photo_url"] = settings_dict[
                    "talking_photo_url"
                ]

        voice_config = {
            "type": "text",
            "input_text": prompt,
            "voice_id": settings_dict.get(
                "voice_id", "1bd001e7e50f421d891986aad5158bc8"
            ),
        }

        background_config = {
            "type": "color",
            "value": settings_dict.get("background_color", "#000000"),
        }

        return {
            "video_inputs": [
                {
                    "character": character_config,
                    "voice": voice_config,
                    "background": background_config,
                }
            ],
            "dimension": dimension,
            "aspect_ratio": aspect_ratio,
            "test": bool(settings_dict.get("test", False)),
        }

    def generate(
        self,
        prompt: str,
        output_path: str,
        *,
        duration_seconds: float | None = None,
        image_path: str | None = None,
        generation_settings: dict | None = None,
        on_provider_request: Callable[[str], None] | None = None,
    ) -> str:
        if not prompt or not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        headers = self._get_headers()
        payload = self._build_request_payload(
            prompt=prompt,
            duration_seconds=duration_seconds,
            image_path=image_path,
            generation_settings=generation_settings,
        )

        submit_url = f"{self.api_url}/v2/video/generate"
        logger.info(
            "Submitting video generation to HeyGen: %s (mode=%s)",
            self.model.name,
            "image-to-video" if image_path else "text-to-video",
        )

        try:
            response = requests.post(
                submit_url,
                json=payload,
                headers=headers,
                timeout=30.0,
            )
        except requests.exceptions.Timeout as exc:
            raise VideoProviderTimeoutError(
                "HeyGen API request timed out during submission."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise VideoProviderUnavailableError(
                f"Failed to connect to HeyGen API: {exc}"
            ) from exc

        if response.status_code == 401:
            raise VideoProviderUnavailableError(
                "HeyGen authentication failed: Invalid API key."
            )
        if response.status_code == 429:
            raise VideoProviderQuotaError(
                "HeyGen API quota or concurrency limit exceeded."
            )
        if response.status_code >= 500:
            raise VideoProviderUnavailableError(
                f"HeyGen service unavailable (HTTP {response.status_code})."
            )
        if response.status_code != 200:
            raise VideoProviderError(
                f"HeyGen generation submission failed (HTTP {response.status_code}): {response.text}"
            )

        resp_data = response.json()
        error_info = resp_data.get("error")
        if error_info:
            raise VideoProviderError(f"HeyGen error: {error_info}")

        data = resp_data.get("data") or {}
        video_id = data.get("video_id")
        if not video_id:
            raise VideoProviderError(
                "HeyGen did not return a valid video_id."
            )

        logger.info("HeyGen video generation initiated with video_id=%s", video_id)
        if on_provider_request is not None:
            on_provider_request(video_id)

        video_url = self._poll_for_completion(video_id, headers)
        self._download_video(video_url, output)
        self._validate_output(output)
        return str(output)

    def _poll_for_completion(self, video_id: str, headers: dict[str, str]) -> str:
        status_url = f"{self.api_url}/v1/video_status.get"
        start_time = time.monotonic()

        while True:
            if time.monotonic() - start_time > self.timeout_seconds:
                raise VideoProviderTimeoutError(
                    f"HeyGen video generation timed out after {self.timeout_seconds}s for video_id={video_id}"
                )

            try:
                response = requests.get(
                    status_url,
                    params={"video_id": video_id},
                    headers=headers,
                    timeout=20.0,
                )
            except requests.exceptions.RequestException as exc:
                logger.warning(
                    "Temporary error polling HeyGen status for %s: %s",
                    video_id,
                    exc,
                )
                time.sleep(self.poll_interval)
                continue

            if response.status_code == 429:
                raise VideoProviderQuotaError(
                    "HeyGen rate limit exceeded while polling status."
                )
            if response.status_code != 200:
                raise VideoProviderError(
                    f"Failed to check HeyGen video status (HTTP {response.status_code}): {response.text}"
                )

            data = (response.json().get("data") or {})
            status = data.get("status")

            if status == "completed":
                video_url = data.get("video_url")
                if not video_url:
                    raise VideoProviderError(
                        "HeyGen job reported completed but no video_url was provided."
                    )
                return video_url

            if status == "failed":
                err = data.get("error") or "Unknown error"
                raise VideoProviderError(f"HeyGen video generation failed: {err}")

            time.sleep(self.poll_interval)

    def _download_video(self, url: str, output: Path) -> None:
        try:
            with requests.get(url, stream=True, timeout=60.0) as res:
                res.raise_for_status()
                with open(output, "wb") as f:
                    for chunk in res.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
        except Exception as exc:
            raise VideoProviderError(
                f"Failed to download generated video from HeyGen: {exc}"
            ) from exc

    def _validate_output(self, output: Path) -> None:
        if not output.is_file():
            raise VideoProviderError(
                f"HeyGen output file was not created: {output}"
            )
        if output.stat().st_size == 0:
            output.unlink(missing_ok=True)
            raise VideoProviderError("HeyGen output video file is empty.")
