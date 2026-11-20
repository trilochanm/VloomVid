from backend.providers.base import VideoProvider
from backend.providers.model import VideoModel

from backend.providers.fal import (
    FalVideoProvider,
)
from backend.providers.heygen import (
    HeyGenVideoProvider,
)

from backend.providers.huggingface import (
    HuggingFaceVideoProvider,
)

from backend.providers.mock import (
    MockVideoProvider,
)


class VideoProviderFactory:
    """
    Creates the appropriate video provider for
    a selected VideoModel.
    """

    @staticmethod
    def create(
        model: VideoModel,
        *,
        provider_override: str | None = None,
    ) -> VideoProvider:
        """
        Create a provider for the supplied model.

        Args:
            model:
                Selected VideoModel.

            provider_override:
                Optional development/testing override.

        Returns:
            Configured VideoProvider.
        """

        if model is None:
            raise ValueError(
                "Video model cannot be None."
            )

        provider_name = (
            provider_override
            or model.provider
        ).strip().lower()

        # ---------------------------------
        # Mock
        # ---------------------------------

        if provider_name == "mock":

            return MockVideoProvider(
                model=model
            )

        # ---------------------------------
        # fal.ai
        # ---------------------------------

        if provider_name == "heygen":
            return HeyGenVideoProvider(
                model=model
            )

        if provider_name == "fal":

            return FalVideoProvider(
                model=model
            )

        # ---------------------------------
        # Hugging Face
        # ---------------------------------

        if provider_name == "huggingface":

            return HuggingFaceVideoProvider(
                model=model
            )

        # ---------------------------------
        # Unsupported
        # ---------------------------------

        raise ValueError(
            f"Unsupported video provider: "
            f"{provider_name}"
        )