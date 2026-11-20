from __future__ import annotations

from pathlib import Path
from typing import Optional

import requests

from backend.providers.voice import (
    VoiceProvider,
    VoiceRequest,
)
from backend.services.voice_catalog import (
    VoiceCatalogError,
    VoiceCatalogService,
)


class AzureVoiceProvider(VoiceProvider):
    """
    Azure Speech Text-to-Speech provider.

    Voice selection is dynamic.

    Azure's Voice List API is used as the source
    of truth instead of maintaining a hard-coded
    voice dictionary.
    """

    def __init__(
        self,
        *,
        api_key: str,
        region: str,
        timeout_seconds: float = 60.0,
    ):

        if not api_key:
            raise ValueError(
                "Azure Speech API key is required."
            )

        if not region:
            raise ValueError(
                "Azure Speech region is required."
            )

        self.api_key = api_key.strip()
        self.region = region.strip().lower()
        self.timeout_seconds = timeout_seconds

        self.voice_catalog = (
            VoiceCatalogService(
                api_key=self.api_key,
                region=self.region,
            
            )
        )

    # =========================================================
    # PUBLIC API
    # =========================================================

    def generate(
        self,
        request: VoiceRequest,
    ) -> str:
        """
        Generate speech audio using Azure Speech.

        Supported voice selection:

        1. Exact Azure ShortName

           voice="en-IN-NeerjaNeural"

        2. Gender

           voice="female"
           voice="male"

        3. Display/local voice name

           voice="Neerja"

        4. Omit voice / None

           Automatically select a suitable voice.
        """

        self._validate_request(request)

        output_path = Path(
            request.output_path
        )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        voice = self._resolve_voice(
            language=request.language,
            requested_voice=request.voice,
        )

        locale = voice.locale
        short_name = voice.short_name

        ssml = self._build_ssml(
            text=request.text,
            locale=locale,
            voice_name=short_name,
            speed=request.speed,
        )

        audio = self._synthesize(
            ssml=ssml,
        )

        try:

            output_path.write_bytes(audio)

        except OSError as error:

            raise RuntimeError(
                "Unable to write Azure speech "
                f"output to '{output_path}'."
            ) from error

        return str(output_path)

    # =========================================================
    # VOICE RESOLUTION
    # =========================================================

    def _resolve_voice(
        self,
        *,
        language: Optional[str],
        requested_voice: Optional[str],
    ):

        voices = [
            voice
            for voice in self.voice_catalog.list_voices()
            if voice.locale.lower().endswith("-in")
        ]

        if not voices:

            raise RuntimeError(
                "Azure returned no available voices."
            )

        # -----------------------------------------------------
        # Exact Azure ShortName
        # -----------------------------------------------------

        if requested_voice:

            requested = (
                requested_voice
                .strip()
                .lower()
            )

            for voice in voices:

                if (
                    voice.short_name.lower()
                    == requested
                ):
                    return voice

        # -----------------------------------------------------
        # Filter by language
        # -----------------------------------------------------

        language_voices = voices

        if language:

            language_voices = (
                self._filter_by_language(
                    voices,
                    language,
                )
            )

            if not language_voices:

                raise ValueError(
                    "No Azure Speech voices found "
                    f"for language '{language}'."
                )

        # -----------------------------------------------------
        # Gender selection
        # -----------------------------------------------------

        if requested_voice:

            requested = (
                requested_voice
                .strip()
                .lower()
            )

            if requested in {
                "female",
                "f",
                "woman",
            }:

                female = [
                    voice
                    for voice in language_voices
                    if voice.gender.lower()
                    == "female"
                ]

                if female:
                    return self._prefer_neural(
                        female
                    )

            if requested in {
                "male",
                "m",
                "man",
            }:

                male = [
                    voice
                    for voice in language_voices
                    if voice.gender.lower()
                    == "male"
                ]

                if male:
                    return self._prefer_neural(
                        male
                    )

        # -----------------------------------------------------
        # Partial voice-name matching
        # -----------------------------------------------------

        if requested_voice:

            requested = (
                requested_voice
                .strip()
                .lower()
            )

            partial_matches = [
                voice
                for voice in language_voices
                if requested in
                voice.short_name.lower()
                or requested in
                voice.display_name.lower()
                or requested in
                voice.local_name.lower()
            ]

            if partial_matches:

                return self._prefer_neural(
                    partial_matches
                )

        # -----------------------------------------------------
        # Automatic selection
        # -----------------------------------------------------

        return self._prefer_neural(
            language_voices
        )

    # =========================================================
    # LANGUAGE FILTER
    # =========================================================

    @staticmethod
    def _filter_by_language(
        voices,
        language: str,
    ):

        requested = (
            language
            .strip()
            .lower()
        )

        # -----------------------------------------------------
        # Exact locale
        #
        # Example:
        # "en-IN"
        # "hi-IN"
        # "or-IN"
        # -----------------------------------------------------

        exact_locale = [
            voice
            for voice in voices
            if voice.locale.lower()
            == requested
        ]

        if exact_locale:
            return exact_locale

        # -----------------------------------------------------
        # Locale prefix
        #
        # Example:
        # "en"
        # matches "en-IN"
        # -----------------------------------------------------

        if len(requested) == 2:

            prefix_matches = [
                voice
                for voice in voices
                if voice.locale.lower()
                .startswith(
                    requested + "-"
                )
            ]

            if prefix_matches:
                return prefix_matches

        # -----------------------------------------------------
        # Locale name / display name
        #
        # Example:
        # "English"
        # "Hindi"
        # "Odia"
        # -----------------------------------------------------

        matches = [
            voice
            for voice in voices
            if requested in
            voice.locale_name.lower()
            or requested in
            voice.display_name.lower()
            or requested in
            voice.local_name.lower()
        ]

        if matches:
            return matches

        # -----------------------------------------------------
        # Prefer India for common language names.
        #
        # This is not a voice mapping.
        # It simply prefers an Indian locale when
        # Azure has multiple regional variants.
        # -----------------------------------------------------

        indian_matches = [
            voice
            for voice in voices
            if voice.locale.upper()
            .endswith("-IN")
            and (
                requested in
                voice.locale_name.lower()
                or requested in
                voice.display_name.lower()
                or requested in
                voice.local_name.lower()
            )
        ]

        return indian_matches

    # =========================================================
    # VOICE PREFERENCE
    # =========================================================

    @staticmethod
    def _prefer_neural(
        voices,
    ):

        if not voices:
            raise ValueError(
                "No suitable Azure voice found."
            )

        # Prefer normal Neural over NeuralHD
        # when both exist, because Neural voices
        # are broadly compatible with standard
        # TTS synthesis.

        neural = [
            voice
            for voice in voices
            if voice.voice_type.lower()
            == "neural"
        ]

        if neural:
            return sorted(
                neural,
                key=lambda voice:
                    voice.short_name,
            )[0]

        return sorted(
            voices,
            key=lambda voice:
                voice.short_name,
        )[0]

    # =========================================================
    # SSML
    # =========================================================

    @staticmethod
    def _build_ssml(
        *,
        text: str,
        locale: str,
        voice_name: str,
        speed: float,
    ) -> str:

        escaped_text = (
            text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

        rate = (
            AzureVoiceProvider
            ._speed_to_rate(speed)
        )

        return f"""\
<speak version="1.0"
       xmlns="http://www.w3.org/2001/10/synthesis"
       xml:lang="{locale}">
    <voice name="{voice_name}">
        <prosody rate="{rate}">
            {escaped_text}
        </prosody>
    </voice>
</speak>
"""

    # =========================================================
    # SPEED
    # =========================================================

    @staticmethod
    def _speed_to_rate(
        speed: float,
    ) -> str:

        if speed <= 0:
            raise ValueError(
                "Voice speed must be greater than zero."
            )

        # 1.0 = normal
        #
        # 0.8 = -20%
        # 1.2 = +20%
        #
        # Azure SSML accepts percentage rates.

        percentage = (
            (speed - 1.0)
            * 100
        )

        if abs(percentage) < 0.01:
            return "0%"

        sign = (
            "+"
            if percentage > 0
            else ""
        )

        return (
            f"{sign}"
            f"{percentage:.0f}%"
        )

    # =========================================================
    # AZURE SYNTHESIS
    # =========================================================

    def _synthesize(
        self,
        *,
        ssml: str,
    ) -> bytes:

        endpoint = (
            "https://"
            f"{self.region}"
            ".tts.speech.microsoft.com"
            "/cognitiveservices/v1"
        )

        headers = {
            "Ocp-Apim-Subscription-Key":
                self.api_key,

            "Content-Type":
                "application/ssml+xml",

            "X-Microsoft-OutputFormat":
                "riff-24khz-16bit-mono-pcm",

            "User-Agent":
                "AI-Video-Generator",
        }

        try:

            response = requests.post(
                endpoint,
                headers=headers,
                data=ssml.encode("utf-8"),
                timeout=self.timeout_seconds,
            )

        except requests.RequestException as error:

            raise RuntimeError(
                "Unable to connect to Azure "
                f"Speech TTS service: {error}"
            ) from error

        if response.status_code != 200:

            body = response.text[:1000]

            raise RuntimeError(
                "Azure Speech synthesis failed. "
                f"HTTP {response.status_code}: "
                f"{body}"
            )

        if not response.content:

            raise RuntimeError(
                "Azure Speech returned an empty "
                "audio response."
            )

        return response.content

    # =========================================================
    # VALIDATION
    # =========================================================

    @staticmethod
    def _validate_request(
        request: VoiceRequest,
    ):

        if request is None:
            raise ValueError(
                "Voice request cannot be None."
            )

        if not request.text:
            raise ValueError(
                "Voice text cannot be empty."
            )

        if not request.text.strip():
            raise ValueError(
                "Voice text cannot be empty."
            )

        if not request.output_path:
            raise ValueError(
                "Voice output path is required."
            )

        # =========================================================
    # LANGUAGE SUPPORT
    # =========================================================

    def supports_language(
        self,
        language: str,
    ) -> bool:
        """
        Return True when Azure Speech has at least one
        voice matching the requested language.

        The voice catalog is queried dynamically.
        No language list is hard-coded.
        """

        if not language or not language.strip():
            return False

        try:
            voices = self.voice_catalog.list_voices(
                locale=language.strip()
            )

            if voices:
                return True

            # If the caller supplied a language name such
            # as "English", "Hindi", or "Odia", try the
            # catalog's language matching logic.

            voices = self.voice_catalog.list_voices()

            target = (
                language.strip().lower()
            )

            for voice in voices:

                if (
                    target in voice.locale.lower()
                    or target in voice.locale_name.lower()
                    or target in voice.display_name.lower()
                    or target in voice.local_name.lower()
                ):
                    return True

            return False

        except Exception:
            return False