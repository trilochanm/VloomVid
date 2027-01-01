from __future__ import annotations

import base64
from dataclasses import dataclass
import io
import json
import math
import os
from pathlib import Path
import struct
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import wave

from backend.config import settings
from backend.providers.exceptions import (
    VideoProviderError,
    VideoProviderQuotaError,
    VideoProviderTimeoutError,
    VideoProviderUnavailableError,
)
from backend.services.audio_catalog import AudioModelSpec

if settings.FAL_KEY:
    os.environ["FAL_KEY"] = settings.FAL_KEY

import fal_client


@dataclass(frozen=True)
class AudioGenerationResult:
    output_path: str
    provider_request_id: str | None


def _minimal_wav_bytes(duration_seconds: float = 0.5, sample_rate: int = 8000) -> bytes:
    """Create a valid minimal PCM WAV tone locally (for mock mode & tests)."""
    num_samples = max(1, int(sample_rate * duration_seconds))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            val = int(8000 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class MockAudioProvider:
    """Zero-cost local mock audio provider for development & automated testing."""

    def generate(
        self,
        *,
        spec: AudioModelSpec,
        prompt: str,
        output_dir: Path,
        job_id: str,
        duration_seconds: int,
        lyrics: str | None = None,
        instrumental: bool = False,
        loop: bool = False,
        language: str | None = None,
        voice: str | None = None,
        speed: float | None = None,
    ) -> AudioGenerationResult:
        if not prompt or not prompt.strip():
            raise ValueError("Audio prompt cannot be empty.")

        output_dir.mkdir(parents=True, exist_ok=True)
        dest = output_dir / f"{job_id}.wav"
        dest.write_bytes(_minimal_wav_bytes(0.5))
        return AudioGenerationResult(
            output_path=str(dest),
            provider_request_id=f"mock-aud-{job_id}",
        )


MUSIC_LANGUAGE_NAMES: dict[str, str] = {
    "hi": "Hindi",
    "or": "Odia",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "bn": "Bengali",
    "mr": "Marathi",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "ur": "Urdu",
    "en": "English",
}


def _apply_music_language_cue(
    prompt_text: str,
    language: str | None,
    *,
    instrumental: bool = False,
    max_length: int | None = None,
) -> str:
    """Ensure the selected language is explicitly reflected in music style tags."""
    clean = prompt_text.strip()
    lang_code = (language or "").strip().lower()
    lang_name = MUSIC_LANGUAGE_NAMES.get(lang_code)
    if not lang_name or lang_name.lower() in clean.lower():
        return clean[:max_length] if max_length else clean
    cue = f"{lang_name} instrumental music" if instrumental else f"{lang_name} vocals, {lang_name} music"
    combined = f"{cue}, {clean}"
    if max_length and len(combined) > max_length:
        return combined[:max_length].rstrip(" ,")
    return combined


class FalAudioProvider:
    """Direct fal.ai music and sound-effects generation provider."""

    def __init__(self) -> None:
        if not settings.FAL_KEY:
            raise VideoProviderError(
                "FAL_KEY is not configured. Add FAL_KEY to the .env file."
            )
        os.environ["FAL_KEY"] = settings.FAL_KEY

    @staticmethod
    def _extract_audio_entry(result: object) -> tuple[str | None, str]:
        if not isinstance(result, dict):
            return None, ""
        for key in ("audio", "audio_file", "output"):
            val = result.get(key)
            if isinstance(val, dict) and val.get("url"):
                return str(val["url"]), str(val.get("content_type") or "")
            if isinstance(val, str) and val.startswith("http"):
                return val, ""
        return None, ""

    def generate(
        self,
        *,
        spec: AudioModelSpec,
        prompt: str,
        output_dir: Path,
        job_id: str,
        duration_seconds: int,
        lyrics: str | None = None,
        instrumental: bool = False,
        loop: bool = False,
        language: str | None = None,
        voice: str | None = None,
        speed: float | None = None,
    ) -> AudioGenerationResult:
        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Audio prompt cannot be empty.")

        os.environ["FAL_KEY"] = settings.FAL_KEY
        output_dir.mkdir(parents=True, exist_ok=True)

        if spec.model == "ace-step":
            music_prompt = _apply_music_language_cue(
                clean_prompt,
                language,
                instrumental=bool(instrumental),
            )
            arguments: dict = {
                "prompt": music_prompt,
                "duration": float(duration_seconds),
                "instrumental": bool(instrumental),
            }
        elif spec.model == "ace-step-lyrics":
            clean_lyrics = (lyrics or "").strip()
            if not clean_lyrics:
                raise ValueError("ACE-Step Indian Songs requires song lyrics.")
            song_tags = _apply_music_language_cue(
                clean_prompt,
                language,
                instrumental=False,
            )
            arguments = {
                "tags": song_tags,
                "lyrics": clean_lyrics,
                "duration": float(duration_seconds),
            }
        elif spec.model == "kokoro-hindi":
            arguments = {
                "prompt": clean_prompt,
                "voice": (voice or spec.default_voice or "hf_alpha").strip(),
                "speed": float(speed if speed is not None else 1.0),
            }
        elif spec.model in {"elevenlabs-indian-tts", "elevenlabs-v3-indic"}:
            arguments = {
                "text": clean_prompt,
                "voice": (voice or spec.default_voice or "Aria").strip(),
                "speed": float(speed if speed is not None else 1.0),
            }
            if language and language.strip():
                arguments["language_code"] = language.strip().lower()
        elif spec.model == "mmaudio-v2":
            arguments = {
                "prompt": clean_prompt,
                "duration": float(duration_seconds),
            }
        elif spec.model == "elevenlabs-sfx":
            arguments = {
                "text": clean_prompt,
                "duration_seconds": float(duration_seconds),
                "loop": bool(loop),
            }
        elif spec.model == "minimax-music":
            clean_lyrics = (lyrics or "").strip()
            if not clean_lyrics:
                raise ValueError("MiniMax Music requires song lyrics.")
            minimax_prompt = _apply_music_language_cue(
                clean_prompt,
                language,
                instrumental=False,
                max_length=300,
            )
            arguments = {
                "prompt": minimax_prompt,
                "lyrics_prompt": clean_lyrics,
            }
        else:
            arguments = {
                "prompt": clean_prompt,
                "duration": float(duration_seconds),
            }

        provider_request_id: str | None = None

        def _capture_request_id(req_id: str) -> None:
            nonlocal provider_request_id
            provider_request_id = req_id

        try:
            result = fal_client.subscribe(
                spec.fal_model_id,
                arguments=arguments,
                on_enqueue=_capture_request_id,
            )
        except Exception as exc:
            message = str(exc)
            lowered = message.lower()
            if "quota" in lowered or "insufficient" in lowered or "exhausted" in lowered or "402" in lowered:
                raise VideoProviderQuotaError(f"fal.ai quota error: {message}") from exc
            if "timeout" in lowered or "timed out" in lowered:
                raise VideoProviderTimeoutError(f"fal.ai audio timeout: {message}") from exc
            if "503" in lowered or "502" in lowered or "unavailable" in lowered:
                raise VideoProviderUnavailableError(f"fal.ai unavailable: {message}") from exc
            raise VideoProviderError(f"fal.ai audio generation failed: {message}") from exc

        audio_url, content_type = self._extract_audio_entry(result)
        if not audio_url:
            raise VideoProviderError("fal.ai audio generation completed, but no audio URL was returned.")

        lower_ct = content_type.lower()
        lower_url = audio_url.lower()
        if "mpeg" in lower_ct or "mp3" in lower_ct or lower_url.endswith(".mp3"):
            ext = ".mp3"
        elif "flac" in lower_ct or lower_url.endswith(".flac"):
            ext = ".flac"
        elif "ogg" in lower_ct or lower_url.endswith(".ogg"):
            ext = ".ogg"
        else:
            ext = ".wav"

        dest = output_dir / f"{job_id}{ext}"
        try:
            with urlopen(audio_url, timeout=90) as resp:
                dest.write_bytes(resp.read())
        except (HTTPError, URLError, OSError) as exc:
            raise VideoProviderError(f"Failed to download generated audio: {exc}") from exc

        return AudioGenerationResult(
            output_path=str(dest),
            provider_request_id=provider_request_id,
        )


SARVAM_LANGUAGE_CODES: dict[str, str] = {
    "or": "od-IN",
    "hi": "hi-IN",
    "ta": "ta-IN",
    "te": "te-IN",
    "bn": "bn-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "pa": "pa-IN",
    "en": "en-IN",
}


class SarvamAudioProvider:
    """Direct Sarvam AI Bulbul V3 TTS provider (native Odia od-IN & 10 Indian languages)."""

    API_URL = "https://api.sarvam.ai/text-to-speech"

    def __init__(self) -> None:
        if not settings.SARVAM_API_KEY:
            raise VideoProviderError(
                "SARVAM_API_KEY is not configured. Add SARVAM_API_KEY to the .env file."
            )

    def generate(
        self,
        *,
        spec: AudioModelSpec,
        prompt: str,
        output_dir: Path,
        job_id: str,
        duration_seconds: int,
        lyrics: str | None = None,
        instrumental: bool = False,
        loop: bool = False,
        language: str | None = None,
        voice: str | None = None,
        speed: float | None = None,
    ) -> AudioGenerationResult:
        clean_prompt = (prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Audio prompt cannot be empty.")

        output_dir.mkdir(parents=True, exist_ok=True)
        lang_key = (language or "or").strip().lower()
        target_lang = SARVAM_LANGUAGE_CODES.get(lang_key, "od-IN")
        payload = {
            "text": clean_prompt,
            "target_language_code": target_lang,
            "model": spec.fal_model_id,
            "speaker": (voice or spec.default_voice or "shubh").strip(),
            "pace": float(speed if speed is not None else 1.0),
            "speech_sample_rate": 22050,
            "output_audio_codec": "wav",
        }
        req = Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "api-subscription-key": settings.SARVAM_API_KEY,
            },
            method="POST",
        )
        try:
            with urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            err_text = exc.read().decode("utf-8", errors="ignore")
            if exc.code == 402 or "quota" in err_text.lower():
                raise VideoProviderQuotaError(f"Sarvam quota error: {err_text}") from exc
            raise VideoProviderError(f"Sarvam TTS failed ({exc.code}): {err_text}") from exc
        except (URLError, OSError) as exc:
            raise VideoProviderUnavailableError(f"Sarvam TTS unreachable: {exc}") from exc

        audios = body.get("audios") if isinstance(body, dict) else None
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise VideoProviderError("Sarvam TTS completed, but no audio data was returned.")

        dest = output_dir / f"{job_id}.wav"
        dest.write_bytes(base64.b64decode(audios[0]))
        return AudioGenerationResult(
            output_path=str(dest),
            provider_request_id=body.get("request_id") if isinstance(body, dict) else None,
        )


def get_audio_provider(provider_name: str = "fal") -> FalAudioProvider | SarvamAudioProvider | MockAudioProvider:
    if settings.VIDEO_PROVIDER.strip().lower() == "mock":
        return MockAudioProvider()
    if provider_name.strip().lower() == "sarvam":
        return SarvamAudioProvider()
    return FalAudioProvider()
