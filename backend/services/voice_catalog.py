from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

import requests

from backend.config import settings


class VoiceCatalogError(RuntimeError):
    """Raised when Azure voice catalog retrieval fails."""


@dataclass(frozen=True)
class VoiceInfo:
    """
    Normalized Azure Speech voice metadata.
    """

    short_name: str
    display_name: str
    local_name: str
    locale: str
    locale_name: str
    gender: str
    voice_type: str
    status: str
    sample_rate_hz: int | None
    styles: tuple[str, ...]


class VoiceCatalogService:
    """
    Dynamically retrieves the voices available from
    the configured Azure Speech resource.

    Nothing is hard-coded here.

    Azure remains the source of truth.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        region: str | None = None,
        timeout_seconds: float = 20.0,
    ):

        self.api_key = (
            api_key
            if api_key is not None
            else settings.AZURE_SPEECH_KEY
        )

        self.region = (
            region
            if region is not None
            else settings.AZURE_SPEECH_REGION
        )

        self.timeout_seconds = (
            timeout_seconds
        )

        if not self.api_key:
            raise VoiceCatalogError(
                "AZURE_SPEECH_KEY is not configured."
            )

        if not self.region:
            raise VoiceCatalogError(
                "AZURE_SPEECH_REGION is not configured."
            )

    # =========================================================
    # PUBLIC API
    # =========================================================

    def list_voices(
        self,
        *,
        locale: str | None = None,
        gender: str | None = None,
        voice_type: str | None = None,
        status: str | None = None,
    ) -> list[VoiceInfo]:
        """
        Retrieve and optionally filter Azure voices.

        Examples:

            list_voices()

            list_voices(
                locale="en-IN"
            )

            list_voices(
                locale="hi-IN",
                gender="Female"
            )
        """

        raw_voices = self._fetch_raw_voices()

        voices = [
            self._normalize_voice(item)
            for item in raw_voices
        ]

        voices = self._filter(
            voices,
            locale=locale,
            gender=gender,
            voice_type=voice_type,
            status=status,
        )

        voices.sort(
            key=lambda voice: (
                voice.locale,
                voice.gender,
                voice.short_name,
            )
        )

        return voices

    def list_indian_voices(self) -> list[VoiceInfo]:
        """
        Return only voices belonging to Indian locales.

        Azure remains the source of truth.
        """

        voices = self.list_voices()

        return [
        voice
        for voice in voices
        if voice.locale.lower().endswith("-in")
        ]

    def list_locales(self) -> list[str]:
        """
        Return all unique locales available
        from the Azure resource.
        """

        voices = self.list_voices()

        return sorted(
            {
                voice.locale
                for voice in voices
            }
        )

    def list_languages(self) -> list[str]:
        """
        Return unique locale names.

        Example:

            English (India)
            Hindi (India)
            Odia (India)
        """

        voices = self.list_voices()

        return sorted(
            {
                voice.locale_name
                for voice in voices
                if voice.locale_name
            }
        )

    def list_indian_voices(
        self,
    ) -> list[VoiceInfo]:
        """
        Return voices whose locale ends with -IN.
        """

        voices = self.list_voices()

        return [
            voice
            for voice in voices
            if voice.locale.upper().endswith(
                "-IN"
            )
        ]

    def find_voice(
        self,
        short_name: str,
    ) -> VoiceInfo | None:
        """
        Find a specific Azure voice.
        """

        voices = self.list_voices()

        target = short_name.strip().lower()

        for voice in voices:

            if (
                voice.short_name.lower()
                == target
            ):
                return voice

        return None

    # =========================================================
    # AZURE API
    # =========================================================

    def _fetch_raw_voices(
        self,
    ) -> list[dict[str, Any]]:

        endpoint = (
            self._build_voice_list_endpoint()
        )

        headers = {
            "Ocp-Apim-Subscription-Key":
                self.api_key,
            "Accept": "application/json",
        }

        try:

            response = requests.get(
                endpoint,
                headers=headers,
                timeout=self.timeout_seconds,
            )

        except requests.RequestException as error:

            raise VoiceCatalogError(
                "Unable to connect to Azure Speech "
                f"voice catalog: {error}"
            ) from error

        if response.status_code != 200:

            # Never include the API key in the
            # exception message.

            body = response.text[:1000]

            raise VoiceCatalogError(
                "Azure Speech voice catalog request "
                f"failed with HTTP "
                f"{response.status_code}: {body}"
            )

        try:

            data = response.json()

        except ValueError as error:

            raise VoiceCatalogError(
                "Azure returned invalid JSON "
                "for the voice catalog."
            ) from error

        if not isinstance(data, list):

            raise VoiceCatalogError(
                "Unexpected Azure voice catalog "
                "response format."
            )

        return data

    # =========================================================
    # ENDPOINT
    # =========================================================

    def _build_voice_list_endpoint(self) -> str:
        return (
            f"https://{self.region}.tts.speech.microsoft.com/"
        "cognitiveservices/voices/list"
        )

    

        if not endpoint:
            raise VoiceCatalogError(
                "AZURE_SPEECH_ENDPOINT is not configured."
            )

        return (
            f"{endpoint}/"
            "tts/cognitiveservices/voices/list"
        )

        # Resource endpoints support the voices/list
        # path. The regional endpoint is also useful
        # when the resource hostname isn't stored.
        #
        # For our Speech resource, use the regional
        # endpoint.

        return (
            "https://"
            f"{region}"
            ".tts.speech.microsoft.com/"
            "cognitiveservices/voices/list"
        )

    # =========================================================
    # NORMALIZATION
    # =========================================================

    @staticmethod
    def _normalize_voice(
        item: dict[str, Any],
    ) -> VoiceInfo:

        short_name = str(
            item.get("ShortName", "")
        )

        if not short_name:

            raise VoiceCatalogError(
                "Azure returned a voice without "
                "ShortName."
            )

        styles_value = item.get(
            "StyleList",
            [],
        )

        if styles_value is None:
            styles_value = []

        if not isinstance(
            styles_value,
            list,
        ):
            styles_value = []

        styles = tuple(
            str(style)
            for style in styles_value
        )

        sample_rate = (
            item.get("SampleRateHertz")
        )

        try:

            sample_rate_hz = (
                int(sample_rate)
                if sample_rate is not None
                else None
            )

        except (
            TypeError,
            ValueError,
        ):

            sample_rate_hz = None

        return VoiceInfo(
            short_name=short_name,
            display_name=str(
                item.get(
                    "DisplayName",
                    "",
                )
            ),
            local_name=str(
                item.get(
                    "LocalName",
                    "",
                )
            ),
            locale=str(
                item.get(
                    "Locale",
                    "",
                )
            ),
            locale_name=str(
                item.get(
                    "LocaleName",
                    "",
                )
            ),
            gender=str(
                item.get(
                    "Gender",
                    "",
                )
            ),
            voice_type=str(
                item.get(
                    "VoiceType",
                    "",
                )
            ),
            status=str(
                item.get(
                    "Status",
                    "",
                )
            ),
            sample_rate_hz=sample_rate_hz,
            styles=styles,
        )

    # =========================================================
    # FILTERING
    # =========================================================

    @staticmethod
    def _filter(
        voices: list[VoiceInfo],
        *,
        locale: str | None,
        gender: str | None,
        voice_type: str | None,
        status: str | None,
    ) -> list[VoiceInfo]:

        result = voices

        if locale:

            target = (
                locale.strip().lower()
            )

            result = [
                voice
                for voice in result
                if voice.locale.lower()
                == target
            ]

        if gender:

            target = (
                gender.strip().lower()
            )

            result = [
                voice
                for voice in result
                if voice.gender.lower()
                == target
            ]

        if voice_type:

            target = (
                voice_type.strip().lower()
            )

            result = [
                voice
                for voice in result
                if voice.voice_type.lower()
                == target
            ]

        if status:

            target = (
                status.strip().lower()
            )

            result = [
                voice
                for voice in result
                if voice.status.lower()
                == target
            ]

        return result

    # =========================================================
    # SERIALIZATION
    # =========================================================

    @staticmethod
    def to_dict(
        voice: VoiceInfo,
    ) -> dict[str, Any]:

        return asdict(voice)


        # =========================================================
    # DYNAMIC VOICE SELECTION
    # =========================================================

    def select_best_voice(
        self,
        *,
        locale: str,
        gender: str | None = None,
        preferred_styles: tuple[str, ...] = (),
        voice_type: str | None = "Neural",
        status: str | None = "GA",
    ) -> VoiceInfo:
        """
        Dynamically select the best available Azure voice.

        Azure remains the source of truth.

        Selection priority:

        1. Exact locale
        2. Requested gender, when supplied
        3. Requested voice type
        4. GA/available voices
        5. Preferred style match
        6. Stable alphabetical fallback

        No voice name is hard-coded.
        """

        voices = self.list_voices(
            locale=locale,
            gender=gender,
            voice_type=voice_type,
            status=status,
        )

        # -----------------------------------------------------
        # If no voice matches the requested status/type,
        # relax those filters while keeping the locale.
        # -----------------------------------------------------

        if not voices:

            voices = self.list_voices(
                locale=locale,
                gender=gender,
            )

        # -----------------------------------------------------
        # If still nothing, fail clearly.
        # -----------------------------------------------------

        if not voices:

            raise VoiceCatalogError(
                "No Azure voice found for "
                f"locale={locale!r}, "
                f"gender={gender!r}"
            )

        # -----------------------------------------------------
        # Normalize preferred styles
        # -----------------------------------------------------

        preferred = {
            style.strip().lower()
            for style in preferred_styles
            if style and style.strip()
        }

        # -----------------------------------------------------
        # Score candidates
        # -----------------------------------------------------

        def score(voice: VoiceInfo) -> tuple:
            voice_styles = {
                style.strip().lower()
                for style in voice.styles
            }

            style_matches = len(
                preferred.intersection(
                    voice_styles
                )
            )

            neural_bonus = (
                1
                if voice.voice_type.lower()
                == "neural"
                else 0
            )

            ga_bonus = (
                1
                if voice.status.lower()
                == "ga"
                else 0
            )

            # Higher values should rank first.
            return (
                style_matches,
                neural_bonus,
                ga_bonus,
                -len(voice.short_name),
                voice.short_name.lower(),
            )

        # -----------------------------------------------------
        # Select highest-scoring candidate
        # -----------------------------------------------------

        voices.sort(
            key=score,
            reverse=True,
        )

        return voices[0]