from __future__ import annotations

import subprocess
from pathlib import Path

from backend.providers.voice import (
    VoiceProvider,
    VoiceRequest,
)


class MockVoiceProviderError(RuntimeError):
    """Raised when mock voice generation fails."""


class MockVoiceProvider(VoiceProvider):
    """
    Local development voice provider.

    This does NOT produce real human speech.

    It creates a valid WAV audio signal so the complete
    video/audio pipeline can be tested without API costs.

    Language and voice metadata are still accepted so the
    production architecture can be tested now.
    """

    SUPPORTED_LANGUAGES = {
        "english",
        "hindi",
        "odia",
        "bengali",
        "tamil",
        "telugu",
        "marathi",
        "gujarati",
        "kannada",
        "malayalam",
        "punjabi",
        "urdu",
    }

    def __init__(
        self,
        ffmpeg_command: str = "ffmpeg",
    ):
        self.ffmpeg_command = ffmpeg_command

    def supports_language(
        self,
        language: str,
    ) -> bool:

        normalized = (
            language
            .strip()
            .lower()
        )

        return normalized in self.SUPPORTED_LANGUAGES

    def generate(
        self,
        request: VoiceRequest,
    ) -> str:

        self._validate_request(request)

        output = Path(
            request.output_path
        )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        duration = (
            request.duration_seconds
            if request.duration_seconds is not None
            else 5.0
        )

        # Different frequencies let us verify that
        # different voice/language requests are actually
        # reaching the provider.
        frequency_map = {
            "english": 440,
            "hindi": 494,
            "odia": 523,
            "bengali": 554,
            "tamil": 587,
            "telugu": 622,
            "marathi": 659,
            "gujarati": 698,
            "kannada": 740,
            "malayalam": 784,
            "punjabi": 831,
            "urdu": 880,
        }

        language = (
            request.language
            .strip()
            .lower()
        )

        frequency = frequency_map.get(
            language,
            440,
        )

        command = [
            self.ffmpeg_command,
            "-y",
            "-f",
            "lavfi",
            "-i",
            (
                f"sine="
                f"frequency={frequency}:"
                f"sample_rate=44100"
            ),
            "-t",
            str(duration),
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(output),
        ]

        try:

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:

            raise MockVoiceProviderError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        if result.returncode != 0:

            raise MockVoiceProviderError(
                "Mock voice generation failed.\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}"
            )

        if not output.exists():

            raise MockVoiceProviderError(
                f"Voice file was not created: {output}"
            )

        if output.stat().st_size == 0:

            raise MockVoiceProviderError(
                f"Voice file is empty: {output}"
            )

        return str(output)

    def _validate_request(
        self,
        request: VoiceRequest,
    ) -> None:

        if not request.text.strip():

            raise MockVoiceProviderError(
                "Voiceover text cannot be empty."
            )

        if not request.language.strip():

            raise MockVoiceProviderError(
                "Language cannot be empty."
            )

        if not self.supports_language(
            request.language
        ):

            raise MockVoiceProviderError(
                f"Unsupported language: "
                f"{request.language}"
            )

        if request.speed <= 0:

            raise MockVoiceProviderError(
                "Voice speed must be greater than zero."
            )

        if (
            request.duration_seconds is not None
            and request.duration_seconds <= 0
        ):

            raise MockVoiceProviderError(
                "Voiceover duration must be greater than zero."
            )