import os
import time
import logging
from abc import ABC, abstractmethod
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import InferenceClient


load_dotenv()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


class VideoGenerationError(Exception):
    """Raised when video generation fails."""


class VideoProvider(ABC):
    """Provider interface for video generation."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        output_path: str,
    ) -> str:
        raise NotImplementedError


class HuggingFaceVideoProvider(VideoProvider):
    """Hugging Face Inference Provider implementation."""

    def __init__(self):

        self.api_key = os.getenv("HF_TOKEN")

        if not self.api_key:
            raise RuntimeError(
                "HF_TOKEN is missing from .env"
            )

        self.model = os.getenv(
            "HF_VIDEO_MODEL",
            "Wan-AI/Wan2.2-TI2V-5B",
        )

        self.provider = os.getenv(
            "HF_VIDEO_PROVIDER",
            "fal-ai",
        )

        self.client = InferenceClient(
            provider=self.provider,
            api_key=self.api_key,
            timeout=900,
        )

    def generate(
        self,
        prompt: str,
        output_path: str,
    ) -> str:

        if not prompt or not prompt.strip():
            raise ValueError(
                "Video prompt cannot be empty."
            )

        logger.info(
            "Starting video generation | model=%s | provider=%s",
            self.model,
            self.provider,
        )

        start_time = time.time()

        try:

            video_bytes = self.client.text_to_video(
                prompt=prompt.strip(),
                model=self.model,
                num_frames=81,
                num_inference_steps=30,
                guidance_scale=5.0,
                negative_prompt=[
                    "blurry",
                    "distorted",
                    "low quality",
                    "flickering",
                    "warped",
                    "text",
                    "watermark",
                    "logo",
                ],
            )

        except Exception as exc:

            logger.exception(
                "Video generation failed."
            )

            raise VideoGenerationError(
                f"Video generation failed: {exc}"
            ) from exc

        if not video_bytes:
            raise VideoGenerationError(
                "Video provider returned empty data."
            )

        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        output.write_bytes(video_bytes)

        elapsed = time.time() - start_time

        logger.info(
            "Video generated successfully | %.2f seconds | %s",
            elapsed,
            output,
        )

        return str(output)


class VideoGenerator:
    """Application-level video generation service."""

    def __init__(self):

        self.provider = HuggingFaceVideoProvider()

    def generate(
        self,
        prompt: str,
        output_path: str = "outputs/generated.mp4",
    ) -> str:

        return self.provider.generate(
            prompt=prompt,
            output_path=output_path,
        )