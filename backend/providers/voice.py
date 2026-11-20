from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class VoiceRequest:
    """Parameters required to generate speech."""

    text: str
    output_path: str
    language: str = "English"
    voice: str = "default"
    speed: float = 1.0
    pitch: float = 0.0
    duration_seconds: float | None = None


class VoiceProvider(ABC):
    """
    Abstract interface for all voice providers.

    Real providers such as ElevenLabs, Google Cloud TTS,
    Azure Speech, etc. can implement this interface later.
    """

    @abstractmethod
    def generate(
        self,
        request: VoiceRequest,
    ) -> str:
        """
        Generate speech audio.

        Returns:
            Path to generated audio.
        """

        raise NotImplementedError

    @abstractmethod
    def supports_language(
        self,
        language: str,
    ) -> bool:
        """Return whether the provider supports a language."""

        raise NotImplementedError