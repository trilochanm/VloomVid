from abc import ABC, abstractmethod
from collections.abc import Callable


class VideoProvider(ABC):
    """
    Abstract interface for all video providers.

    Any provider must implement generate().
    """

    @abstractmethod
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
        """
        Generate a video from a text prompt.

        Args:
            prompt: Text-to-video prompt.
            output_path: Desired output MP4 path.
            duration_seconds: Requested output duration, when supported.

        Returns:
            Path to the generated MP4 file.
        """

        raise NotImplementedError