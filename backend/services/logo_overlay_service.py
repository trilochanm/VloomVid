from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from backend.config import settings


ALLOWED_LOGO_POSITIONS = frozenset({
    "top-right",
    "top-left",
    "bottom-right",
    "bottom-left",
})

_LOGO_ID_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|webp)$")


class LogoOverlayError(RuntimeError):
    """Raised when brand logo compositing fails."""


def get_logo_upload_dir() -> Path:
    return (Path(settings.OUTPUT_DIR) / "uploads" / "logos").resolve()


def resolve_brand_logo_path(logo_id: str) -> Path:
    """Validate a brand_logo_id and return its resolved file path inside uploads/logos."""
    cleaned = (logo_id or "").strip()
    if not _LOGO_ID_RE.match(cleaned):
        raise ValueError("Invalid brand_logo_id format.")
    logo_root = get_logo_upload_dir()
    candidate = (logo_root / cleaned).resolve()
    try:
        candidate.relative_to(logo_root)
    except ValueError as exc:
        raise ValueError("Invalid brand_logo_id path.") from exc
    if not candidate.is_file():
        raise ValueError("Brand logo file not found. Please re-upload your logo.")
    return candidate


def normalize_logo_position(position: str | None) -> str:
    cleaned = (position or "top-right").strip().lower()
    if cleaned not in ALLOWED_LOGO_POSITIONS:
        raise ValueError(
            f"Unsupported brand_logo_position '{position}'. "
            f"Choose one of: {', '.join(sorted(ALLOWED_LOGO_POSITIONS))}."
        )
    return cleaned


class LogoOverlayService:
    """Composites a brand logo onto a finished MP4 video using ffmpeg."""

    def __init__(
        self,
        ffmpeg_command: str = "ffmpeg",
        ffprobe_command: str = "ffprobe",
    ):
        self.ffmpeg_command = ffmpeg_command
        self.ffprobe_command = ffprobe_command

    def _probe_video_dimensions(self, video_path: Path) -> tuple[int, int]:
        cmd = [
            self.ffprobe_command,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(video_path),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise LogoOverlayError(f"ffprobe not available: {exc}") from exc

        if result.returncode != 0:
            raise LogoOverlayError(
                f"ffprobe failed for '{video_path}': {result.stderr.strip()}"
            )

        try:
            payload = json.loads(result.stdout or "{}")
            stream = (payload.get("streams") or [{}])[0]
            width = int(stream["width"])
            height = int(stream["height"])
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise LogoOverlayError(
                f"Could not determine video dimensions for '{video_path}'."
            ) from exc

        if width <= 0 or height <= 0:
            raise LogoOverlayError(f"Invalid video dimensions: {width}x{height}")
        return width, height

    def apply_logo(
        self,
        video_path: str | Path,
        logo_path: str | Path,
        *,
        position: str = "top-right",
        opacity: float = 0.90,
        margin_px: int = 24,
    ) -> str:
        """
        Overlay a brand logo onto video_path in-place (atomic replace) and
        return the resulting video path string.
        """
        video = Path(video_path)
        logo = Path(logo_path)
        if not video.is_file() or video.stat().st_size == 0:
            raise LogoOverlayError(f"Video file missing or empty: {video}")
        if not logo.is_file() or logo.stat().st_size == 0:
            raise LogoOverlayError(f"Logo file missing or empty: {logo}")

        pos = normalize_logo_position(position)
        clamped_opacity = max(0.1, min(1.0, float(opacity)))

        width, height = self._probe_video_dimensions(video)
        # Keep wide banner logos and square logos cleanly proportioned.
        max_w = max(80, int(width * 0.24))
        max_h = max(48, int(height * 0.14))
        pad = max(12, min(margin_px, int(min(width, height) * 0.04)))

        coords = {
            "top-left": (f"{pad}", f"{pad}"),
            "top-right": (f"main_w-overlay_w-{pad}", f"{pad}"),
            "bottom-left": (f"{pad}", f"main_h-overlay_h-{pad}"),
            "bottom-right": (f"main_w-overlay_w-{pad}", f"main_h-overlay_h-{pad}"),
        }
        x_expr, y_expr = coords[pos]

        filter_complex = (
            f"[1:v]format=rgba,"
            f"scale=w={max_w}:h={max_h}:force_original_aspect_ratio=decrease,"
            f"colorchannelmixer=aa={clamped_opacity:.2f}[logo];"
            f"[0:v][logo]overlay={x_expr}:{y_expr}:format=auto[outv]"
        )

        temp_output = video.with_name(f"{video.stem}.branded{video.suffix}")
        cmd = [
            self.ffmpeg_command,
            "-y",
            "-i",
            str(video),
            "-i",
            str(logo),
            "-filter_complex",
            filter_complex,
            "-map",
            "[outv]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(temp_output),
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError as exc:
            temp_output.unlink(missing_ok=True)
            raise LogoOverlayError(f"ffmpeg not available: {exc}") from exc

        if result.returncode != 0 or not temp_output.is_file() or temp_output.stat().st_size == 0:
            temp_output.unlink(missing_ok=True)
            raise LogoOverlayError(
                f"ffmpeg logo overlay failed: {result.stderr.strip()[-500:]}"
            )

        os.replace(temp_output, video)
        return str(video)
