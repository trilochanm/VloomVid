from __future__ import annotations

from pathlib import Path
import os

from huggingface_hub import InferenceClient


class HuggingFaceVideoError(RuntimeError):
    """Raised when Hugging Face video generation fails."""


class HuggingFaceVideoProvider:
    """
    Hugging Face text-to-video provider.

    Uses Hugging Face Inference Providers rather than
    downloading the video-generation model locally.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "Wan-AI/Wan2.2-TI2V-5B",
        provider: str = "fal-ai",
    ):
        self.api_key = (
            api_key
            or os.getenv("HF_TOKEN")
            or os.getenv("HUGGINGFACE_API_KEY")
        )

        if not self.api_key:
            raise HuggingFaceVideoError(
                "Hugging Face API key is missing. "
                "Set HF_TOKEN in your .env file."
            )

        self.model = model
        self.provider = provider

        self.client = InferenceClient(
            provider=self.provider,
            api_key=self.api_key,
        )

    def generate(
        self,
        *,
        prompt: str,
        output_path: str | Path,
    ) -> str:
        """
        Generate a video from a text prompt.
        """

        if not prompt or not prompt.strip():
            raise HuggingFaceVideoError(
                "Video generation prompt cannot be empty."
            )

        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        print()
        print("=" * 60)
        print("HUGGING FACE VIDEO GENERATION")
        print("=" * 60)
        print(f"Provider : {self.provider}")
        print(f"Model    : {self.model}")
        print(f"Output   : {output}")
        print()
        print("Prompt:")
        print(prompt)
        print("=" * 60)

        try:
            video_bytes = self.client.text_to_video(
                prompt,
                model=self.model,
            )

        except Exception as error:
            raise HuggingFaceVideoError(
                "Hugging Face video generation failed.\n"
                f"Provider: {self.provider}\n"
                f"Model: {self.model}\n"
                f"Error: {error}"
            ) from error

        if not video_bytes:
            raise HuggingFaceVideoError(
                "Hugging Face returned empty video data."
            )

        try:
            output.write_bytes(video_bytes)

        except OSError as error:
            raise HuggingFaceVideoError(
                f"Unable to write generated video: {output}"
            ) from error

        if not output.exists():
            raise HuggingFaceVideoError(
                f"Video file was not created: {output}"
            )

        if output.stat().st_size == 0:
            raise HuggingFaceVideoError(
                f"Generated video is empty: {output}"
            )

        print()
        print(
            f"Video generated successfully: {output}"
        )
        print(
            f"Size: {output.stat().st_size:,} bytes"
        )

        return str(output)