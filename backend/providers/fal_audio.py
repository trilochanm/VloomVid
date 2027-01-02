from __future__ import annotations

import base64
from dataclasses import dataclass
import io
import json
import math
import os
from pathlib import Path
import re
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


_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)

# Phonetic transliteration tables for singing models (MiniMax Music & ACE-Step)
# which reject or mispronounce raw Odia/Indic Unicode scripts.
_INDIC_VOWELS: dict[str, str] = {
    # Odia
    "ଅ": "a", "ଆ": "aa", "ଇ": "i", "ଈ": "ee", "ଉ": "u", "ଊ": "oo", "ଋ": "ru",
    "ଏ": "e", "ଐ": "ai", "ଓ": "o", "ଔ": "au",
    # Devanagari (Hindi / Marathi)
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    # Bengali
    "অ": "o", "আ": "aa", "ই": "i", "ঈ": "ee", "উ": "u", "ঊ": "oo", "ঋ": "ri",
    "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou",
}

_INDIC_CONSONANTS: dict[str, str] = {
    # Odia
    "କ": "k", "ଖ": "kh", "ଗ": "g", "ଘ": "gh", "ଙ": "ng",
    "ଚ": "ch", "ଛ": "chh", "ଜ": "j", "ଝ": "jh", "ଞ": "ny",
    "ଟ": "t", "ଠ": "th", "ଡ": "d", "ଢ": "dh", "ଣ": "n",
    "ତ": "t", "ଥ": "th", "ଦ": "d", "ଧ": "dh", "ନ": "n",
    "ପ": "p", "ଫ": "ph", "ବ": "b", "ଭ": "bh", "ମ": "m",
    "ଯ": "j", "ୟ": "y", "ର": "r", "ଲ": "l", "ଳ": "l", "ୱ": "w", "ଵ": "v",
    "ଶ": "sh", "ଷ": "sh", "ସ": "s", "ହ": "h", "ଡ଼": "r", "ଢ଼": "rh",
    # Devanagari (Hindi / Marathi)
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    # Bengali
    "ক": "k", "খ": "kh", "গ": "g", "ঘ": "gh", "ঙ": "ng",
    "চ": "ch", "ছ": "chh", "জ": "j", "ঝ": "jh", "ঞ": "ny",
    "ট": "t", "ঠ": "th", "ড": "d", "ঢ": "dh", "ণ": "n",
    "ত": "t", "থ": "th", "দ": "d", "ধ": "dh", "ন": "n",
    "প": "p", "ফ": "ph", "ব": "b", "ভ": "bh", "ম": "m",
    "য": "j", "য়": "y", "র": "r", "ল": "l", "শ": "sh", "ষ": "sh", "স": "s", "হ": "h",
}

_INDIC_MATRAS: dict[str, str] = {
    # Odia
    "ା": "a", "ି": "i", "ୀ": "ee", "ୁ": "u", "ୂ": "u", "ୃ": "ru",
    "େ": "e", "ୈ": "ai", "ୋ": "o", "ୌ": "au",
    # Devanagari
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    # Bengali
    "া": "a", "ি": "i", "ী": "ee", "ু": "u", "ূ": "oo", "ৃ": "ri",
    "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou",
}

_INDIC_HALANTS = {"୍", "्", "্"}
_INDIC_NASALS: dict[str, str] = {
    "ଂ": "n", "ଁ": "n", "ଃ": "h",
    "ं": "n", "ँ": "n", "ः": "h",
    "ং": "ng", "ঁ": "n", "ঃ": "h",
}
_INDIC_DIGITS = str.maketrans(
    "୦୧୨୩୪୫୬୭୮୯०१२३४५६७८९০১২৩৪৫৬৭৮৯।",
    "012345678901234567890123456789.",
)
_NON_ASCII_RE = re.compile(r"[^\x00-\x7F]+")


def _transliterate_indic_for_singing(text: str) -> str:
    """Convert Odia/Hindi/Bengali Unicode lyrics into clean Romanized phonetic text."""
    src = text.translate(_INDIC_DIGITS)
    out: list[str] = []
    n = len(src)
    i = 0
    while i < n:
        ch = src[i]
        # Handle Nukta forms like ଡ଼ / ଢ଼
        if i + 1 < n and src[i : i + 2] in _INDIC_CONSONANTS:
            cons = _INDIC_CONSONANTS[src[i : i + 2]]
            i += 2
        elif ch in _INDIC_CONSONANTS:
            cons = _INDIC_CONSONANTS[ch]
            i += 1
        elif ch in _INDIC_VOWELS:
            out.append(_INDIC_VOWELS[ch])
            i += 1
            continue
        elif ch in _INDIC_NASALS:
            out.append(_INDIC_NASALS[ch])
            i += 1
            continue
        elif ch in _INDIC_HALANTS or ch == "\u0B3C" or ch == "\u093C":
            i += 1
            continue
        else:
            out.append(ch)
            i += 1
            continue

        # Special Odia/Hindi conjunct: C + halant + ବ/व -> Cw (e.g. ସ୍ୱପ୍ନ -> swapna)
        if i < n and src[i] in _INDIC_HALANTS:
            out.append(cons)
            i += 1
            if i < n and src[i] in ("ବ", "व"):
                out.append("w")
                i += 1
                if i < n and src[i] in _INDIC_MATRAS:
                    out.append(_INDIC_MATRAS[src[i]])
                    i += 1
                elif i < n and src[i] not in _INDIC_HALANTS:
                    out.append("a")
            continue

        if i < n and src[i] in _INDIC_MATRAS:
            out.append(cons + _INDIC_MATRAS[src[i]])
            i += 1
        else:
            # Inherent 'a' vowel (omitted at end of long Devanagari/Bengali words only if followed by whitespace/punct;
            # kept in Odia where final 'a' is softly pronounced in singing)
            out.append(cons + "a")

    romanized = "".join(out)
    # Strip any remaining unsupported non-ASCII symbols so strict music APIs never 422
    romanized = _NON_ASCII_RE.sub("", romanized)
    return romanized


def _sanitize_music_text(text: str, *, transliterate: bool = False) -> str:
    """Strip emojis/variation selectors and optionally Romanize Indic lyrics for singing models."""
    cleaned = _EMOJI_RE.sub("", text or "")
    if transliterate and any(ord(ch) > 127 for ch in cleaned):
        cleaned = _transliterate_indic_for_singing(cleaned)
    lines = [re.sub(r"[ \t]{2,}", " ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _apply_music_language_cue(
    prompt_text: str,
    language: str | None,
    *,
    instrumental: bool = False,
    max_length: int | None = None,
) -> str:
    """Ensure the selected language is explicitly reflected in music style tags."""
    clean = _sanitize_music_text(prompt_text)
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
            clean_lyrics = _sanitize_music_text(lyrics or "", transliterate=True)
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
            # ElevenLabs V3 (eleven-v3) natively auto-detects Odia & 70+ languages from text
            # and rejects explicit language_code="or" with feature_not_supported on fal.ai.
            clean_lang = (language or "").strip().lower()
            if spec.model == "elevenlabs-indian-tts" and clean_lang and clean_lang != "or":
                arguments["language_code"] = clean_lang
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
            clean_lyrics = _sanitize_music_text(lyrics or "", transliterate=True)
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
                "lyrics_prompt": clean_lyrics[:3000],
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
