from __future__ import annotations

from pathlib import Path

from backend.config import settings

from backend.providers.azure_voice import (
    AzureVoiceProvider,
)

from backend.providers.mock_voice import (
    MockVoiceProvider,
)

from backend.providers.voice import (
    VoiceProvider,
    VoiceRequest,
)

from backend.services.voice_catalog import (
    VoiceCatalogService,
    VoiceCatalogError,
)


class VoiceoverServiceError(RuntimeError):
    """Raised when voiceover service fails."""


class VoiceoverService:
    """
    Application service for multilingual voice generation.

    Production default:
        AzureVoiceProvider

    Voice selection:
        VoiceCatalogService

    Testing:
        MockVoiceProvider can be injected explicitly.

    The service does NOT hard-code Azure voice names.

    Example:

        service = VoiceoverService()

        service.generate(
            text="Welcome to our company.",
            output_path="outputs/voice.wav",
            language="English",
            locale="en-IN",
            gender="Female",
            speed=1.0,
        )

    Explicit voice is still supported when required:

        service.generate(
            text="Test",
            output_path="outputs/test.wav",
            language="English",
            voice="en-IN-KavyaNeural",
        )
    """

    # =========================================================
    # LANGUAGE → DEFAULT LOCALE
    # =========================================================

    LANGUAGE_LOCALES = {
        "english": "en-IN",
        "odia": "or-IN",
        "hindi": "hi-IN",
        "bengali": "bn-IN",
        "tamil": "ta-IN",
        "telugu": "te-IN",
        "marathi": "mr-IN",
        "gujarati": "gu-IN",
        "kannada": "kn-IN",
        "malayalam": "ml-IN",
        "punjabi": "pa-IN",
        "urdu": "ur-IN",
    }

    def __init__(
        self,
        provider: VoiceProvider | None = None,
        *,
        voice_catalog: VoiceCatalogService | None = None,
    ):

        # -----------------------------------------------------
        # Explicit provider injection
        # -----------------------------------------------------

        if provider is not None:

            self.provider = provider

        else:

            # -------------------------------------------------
            # Production Azure provider
            # -------------------------------------------------

            azure_api_key = (
                settings.AZURE_SPEECH_KEY
            )

            azure_region = (
                settings.AZURE_SPEECH_REGION
            )

            if not azure_api_key:

                raise VoiceoverServiceError(
                    "Azure Speech is not configured. "
                    "AZURE_SPEECH_KEY is missing."
                )

            if not azure_region:

                raise VoiceoverServiceError(
                    "Azure Speech is not configured. "
                    "AZURE_SPEECH_REGION is missing."
                )

            self.provider = AzureVoiceProvider(
                api_key=azure_api_key,
                region=azure_region,
            )

        # -----------------------------------------------------
        # Voice catalog
        # -----------------------------------------------------

        self.voice_catalog = (
            voice_catalog
            if voice_catalog is not None
            else VoiceCatalogService()
        )

    # =========================================================
    # LOCALE RESOLUTION
    # =========================================================

    @classmethod
    def resolve_locale(
        cls,
        *,
        language: str,
        locale: str | None = None,
    ) -> str:

        # Explicit locale wins.
        if locale and locale.strip():

            return locale.strip()

        language_key = (
            language.strip().lower()
        )

        resolved = cls.LANGUAGE_LOCALES.get(
            language_key
        )

        if resolved:
            return resolved

        raise VoiceoverServiceError(
            "Unable to determine locale for language "
            f"'{language}'. Please provide an explicit "
            "locale."
        )

    # =========================================================
    # DYNAMIC VOICE RESOLUTION
    # =========================================================

    def resolve_voice(
        self,
        *,
        language: str,
        locale: str | None = None,
        gender: str | None = None,
        preferred_styles: tuple[str, ...] = (),
        voice: str = "default",
    ) -> str:

        # -----------------------------------------------------
        # Explicit voice wins.
        #
        # This is useful for controlled testing and advanced
        # users who explicitly request an Azure voice.
        # -----------------------------------------------------

        if (
            voice
            and voice.strip()
            and voice.strip().lower() != "default"
        ):

            return voice.strip()

        # -----------------------------------------------------
        # Resolve locale dynamically
        # -----------------------------------------------------

        resolved_locale = self.resolve_locale(
            language=language,
            locale=locale,
        )

        # -----------------------------------------------------
        # Ask Azure's live voice catalog for the best voice.
        # -----------------------------------------------------

        try:

            selected = (
                self.voice_catalog.select_best_voice(
                    locale=resolved_locale,
                    gender=gender,
                    preferred_styles=(
                        preferred_styles
                    ),
                )
            )

        except VoiceCatalogError as error:

            raise VoiceoverServiceError(
                "Unable to select a voice for "
                f"locale='{resolved_locale}': {error}"
            ) from error

        return selected.short_name

    # =========================================================
    # GENERATE
    # =========================================================

    def generate(
        self,
        text: str,
        output_path: str | Path,
        *,
        language: str = "English",
        locale: str | None = None,
        gender: str | None = None,
        preferred_styles: tuple[str, ...] = (),
        voice: str = "default",
        speed: float = 1.0,
        pitch: float = 0.0,
        duration_seconds: float | None = None,
    ) -> str:

        # -----------------------------------------------------
        # Validate text
        # -----------------------------------------------------

        if not text.strip():

            raise VoiceoverServiceError(
                "Voiceover text cannot be empty."
            )

        # -----------------------------------------------------
        # Validate language
        # -----------------------------------------------------

        if not language.strip():

            raise VoiceoverServiceError(
                "Language cannot be empty."
            )

        # -----------------------------------------------------
        # Resolve actual voice
        # -----------------------------------------------------

        selected_voice = self.resolve_voice(
            language=language,
            locale=locale,
            gender=gender,
            preferred_styles=preferred_styles,
            voice=voice,
        )

        # -----------------------------------------------------
        # Validate provider capability
        # -----------------------------------------------------

        if not self.provider.supports_language(
            language
        ):

            raise VoiceoverServiceError(
                "Voice provider does not support "
                f"language: {language}"
            )

        # -----------------------------------------------------
        # Build provider request
        # -----------------------------------------------------

        request = VoiceRequest(
            text=text,
            output_path=str(output_path),
            language=language,
            voice=selected_voice,
            speed=speed,
            pitch=pitch,
            duration_seconds=duration_seconds,
        )

        # -----------------------------------------------------
        # Generate
        # -----------------------------------------------------

        try:

            return self.provider.generate(
                request
            )

        except Exception as error:

            raise VoiceoverServiceError(
                "Voiceover generation failed: "
                f"{error}"
            ) from error