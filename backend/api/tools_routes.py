"""Creative Tools media processing endpoints (Video Editor, Subtitles Burn-In, Format Convert).

Uses the ffmpeg binary already installed in the production container, running inside
isolated TemporaryDirectory sandboxes with strict file-size and parameter validation.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from backend.auth.dependencies import get_current_user
from backend.database.models import UserDB
from backend.providers.groq_llm import GroqLLMProvider

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/tools", tags=["Creative Tools"])

MAX_VIDEO_BYTES = 100 * 1024 * 1024  # 100 MB safety ceiling
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
FFMPEG_TIMEOUT_SECONDS = 300

ASPECT_RATIO_MAP: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "1:1": (1, 1),
    "4:5": (4, 5),
}


def _require_ffmpeg() -> str:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise HTTPException(
            status_code=503,
            detail="Media processing engine (ffmpeg) is not available on this server.",
        )
    return ffmpeg_bin


async def _read_validated_video(upload: UploadFile, tmp_dir: Path) -> Path:
    filename = upload.filename or "input.mp4"
    ext = Path(filename).suffix.lower() or ".mp4"
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported video format '{ext}'. Supported: MP4, MOV, WebM, MKV, AVI.",
        )

    data = await upload.read()
    if not data:
        raise HTTPException(status_code=422, detail="Uploaded video file is empty.")
    if len(data) > MAX_VIDEO_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Video file exceeds the 100 MB limit for Creative Tools.",
        )

    input_path = tmp_dir / f"input{ext}"
    input_path.write_bytes(data)
    return input_path


def _run_ffmpeg(cmd: list[str], cwd: Path) -> None:
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=FFMPEG_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        logger.warning("ffmpeg timed out: %s", exc)
        raise HTTPException(
            status_code=504,
            detail="Video processing timed out. Try a shorter clip or lower quality.",
        ) from exc

    if result.returncode != 0:
        err_tail = (result.stderr or "").strip().splitlines()[-3:]
        logger.warning("ffmpeg failed (%s): %s", result.returncode, " | ".join(err_tail))
        raise HTTPException(
            status_code=422,
            detail="Could not process this video file. Please verify the file is a valid video.",
        )


def _build_atempo_chain(speed: float) -> str:
    """Build valid ffmpeg atempo filter chain (each filter supports 0.5..2.0)."""
    clamped = max(0.5, min(2.0, speed))
    return f"atempo={clamped:.3f}"


@router.post("/video-edit")
async def edit_video(
    video: UploadFile = File(...),
    start_sec: float = Form(default=0.0),
    end_sec: float | None = Form(default=None),
    aspect_ratio: str = Form(default="original"),
    speed: float = Form(default=1.0),
    mute: bool = Form(default=False),
    current_user: UserDB = Depends(get_current_user),
) -> Response:
    """Trim, crop aspect ratio, adjust speed, and optionally mute an uploaded video clip."""
    del current_user
    ffmpeg = _require_ffmpeg()

    if start_sec < 0:
        raise HTTPException(status_code=422, detail="start_sec must be >= 0.")
    if end_sec is not None and end_sec <= start_sec:
        raise HTTPException(status_code=422, detail="end_sec must be greater than start_sec.")
    if not (0.5 <= speed <= 2.0):
        raise HTTPException(status_code=422, detail="speed must be between 0.5 and 2.0.")
    if aspect_ratio != "original" and aspect_ratio not in ASPECT_RATIO_MAP:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported aspect_ratio '{aspect_ratio}'.",
        )

    with tempfile.TemporaryDirectory(prefix="trelon_edit_") as tmp:
        tmp_dir = Path(tmp)
        input_path = await _read_validated_video(video, tmp_dir)
        output_path = tmp_dir / "edited.mp4"

        vf_filters: list[str] = []
        if aspect_ratio in ASPECT_RATIO_MAP:
            rw, rh = ASPECT_RATIO_MAP[aspect_ratio]
            vf_filters.append(
                f"crop='min(iw,ih*{rw}/{rh})':'min(ih,iw*{rh}/{rw})'"
            )
        if abs(speed - 1.0) > 0.01:
            vf_filters.append(f"setpts=PTS/{speed:.3f}")
        # Ensure even dimensions for H.264 yuv420p compatibility
        vf_filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")

        cmd = [ffmpeg, "-y"]
        if start_sec > 0:
            cmd.extend(["-ss", f"{start_sec:.3f}"])
        if end_sec is not None:
            cmd.extend(["-to", f"{end_sec:.3f}"])
        cmd.extend(["-i", str(input_path)])
        cmd.extend(["-vf", ",".join(vf_filters)])

        if mute:
            cmd.append("-an")
        else:
            if abs(speed - 1.0) > 0.01:
                cmd.extend(["-af", _build_atempo_chain(speed)])
            cmd.extend(["-c:a", "aac", "-b:a", "128k"])

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )

        _run_ffmpeg(cmd, tmp_dir)
        out_bytes = output_path.read_bytes()

    return Response(
        content=out_bytes,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="trelon-edited.mp4"'},
    )


@router.post("/subtitles")
async def burn_subtitles(
    video: UploadFile = File(...),
    srt_content: str = Form(...),
    font_size: int = Form(default=24),
    position: str = Form(default="bottom"),
    style: str = Form(default="classic"),
    current_user: UserDB = Depends(get_current_user),
) -> Response:
    """Burn styled SRT subtitles directly into an uploaded video clip."""
    del current_user
    ffmpeg = _require_ffmpeg()

    cleaned_srt = srt_content.strip()
    if not cleaned_srt:
        raise HTTPException(status_code=422, detail="Subtitles content must not be empty.")
    if len(cleaned_srt) > 200_000:
        raise HTTPException(status_code=422, detail="Subtitles content is too large.")

    clamped_size = max(14, min(48, font_size))
    alignment_map = {"bottom": 2, "center": 5, "top": 8}
    alignment = alignment_map.get(position, 2)

    if style == "yellow":
        force_style = (
            f"FontName=DejaVu Sans,FontSize={clamped_size},Bold=1,"
            f"PrimaryColour=&H0038D9FF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
            f"Alignment={alignment},MarginV=28"
        )
    elif style == "box":
        force_style = (
            f"FontName=DejaVu Sans,FontSize={clamped_size},Bold=1,"
            f"PrimaryColour=&H00FFFFFF,BackColour=&H99000000,BorderStyle=3,Outline=1,Shadow=0,"
            f"Alignment={alignment},MarginV=28"
        )
    else:
        force_style = (
            f"FontName=DejaVu Sans,FontSize={clamped_size},Bold=1,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
            f"Alignment={alignment},MarginV=28"
        )

    with tempfile.TemporaryDirectory(prefix="trelon_subs_") as tmp:
        tmp_dir = Path(tmp)
        input_path = await _read_validated_video(video, tmp_dir)
        srt_path = tmp_dir / "captions.srt"
        srt_path.write_text(cleaned_srt + "\n", encoding="utf-8")
        output_path = tmp_dir / "subtitled.mp4"

        # Use relative filename 'captions.srt' with cwd=tmp_dir so Windows/Linux drive colons never break ffmpeg filter syntax
        vf = f"subtitles=captions.srt:force_style='{force_style}'"
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(output_path),
        ]

        _run_ffmpeg(cmd, tmp_dir)
        out_bytes = output_path.read_bytes()

    return Response(
        content=out_bytes,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="trelon-subtitled.mp4"'},
    )


@router.post("/convert")
async def convert_video_format(
    video: UploadFile = File(...),
    target_format: str = Form(default="mp4"),
    quality: str = Form(default="high"),
    current_user: UserDB = Depends(get_current_user),
) -> Response:
    """Convert uploaded video between MP4, MOV, WebM, and high-quality Animated GIF."""
    del current_user
    ffmpeg = _require_ffmpeg()

    fmt = re.sub(r"[^a-z0-9]", "", target_format.lower())
    if fmt not in {"mp4", "mov", "webm", "gif"}:
        raise HTTPException(
            status_code=422,
            detail="Unsupported target_format. Choose mp4, mov, webm, or gif.",
        )

    crf_map = {"high": "20", "medium": "24", "compact": "28"}
    crf = crf_map.get(quality.lower(), "22")

    with tempfile.TemporaryDirectory(prefix="trelon_conv_") as tmp:
        tmp_dir = Path(tmp)
        input_path = await _read_validated_video(video, tmp_dir)
        output_path = tmp_dir / f"converted.{fmt}"

        if fmt == "mp4":
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(input_path),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                crf,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
            media_type = "video/mp4"
        elif fmt == "mov":
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(input_path),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                crf,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-f",
                "mov",
                str(output_path),
            ]
            media_type = "video/quicktime"
        elif fmt == "webm":
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(input_path),
                "-c:v",
                "libvpx",
                "-b:v",
                "2M" if quality == "high" else "1M",
                "-crf",
                crf,
                "-c:a",
                "libvorbis",
                str(output_path),
            ]
            media_type = "video/webm"
        else:
            gif_width = 640 if quality == "high" else (480 if quality == "medium" else 360)
            gif_fps = 14 if quality == "high" else 10
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                str(input_path),
                "-vf",
                f"fps={gif_fps},scale={gif_width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
                "-loop",
                "0",
                str(output_path),
            ]
            media_type = "image/gif"

        _run_ffmpeg(cmd, tmp_dir)
        out_bytes = output_path.read_bytes()

    base_name = re.sub(r"[^a-zA-Z0-9_-]", "", Path(video.filename or "trelon").stem) or "trelon"
    return Response(
        content=out_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{base_name}-converted.{fmt}"',
            "X-Converted-Size": str(len(out_bytes)),
        },
    )


class ScriptStoryboardRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=600)
    format: str = Field(default="reel-ad", max_length=40)
    tone: str = Field(default="cinematic", max_length=40)
    language: str = Field(default="en", max_length=20)
    duration_seconds: int = Field(default=15, ge=5, le=60)


class StoryboardScene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_number: int
    timing: str
    visual_prompt: str
    voiceover: str
    on_screen_text: str


class _LLMScriptStoryboard(BaseModel):
    """Strict-schema model for Groq structured JSON output (all fields required, no extra keys)."""

    model_config = ConfigDict(extra="forbid")

    title: str
    hook: str
    voiceover_script: str
    video_prompt: str
    image_prompt: str
    scenes: list[StoryboardScene]


class ScriptStoryboardResponse(BaseModel):
    title: str
    hook: str
    voiceover_script: str
    video_prompt: str
    image_prompt: str
    scenes: list[StoryboardScene]
    engine: str = "groq"


def _build_fallback_storyboard(req: ScriptStoryboardRequest) -> ScriptStoryboardResponse:
    topic = req.topic.strip()
    fmt_labels = {
        "reel-ad": "High-Converting Reel Ad",
        "product-launch": "Product Launch Film",
        "youtube-hook": "YouTube Intro & Hook",
        "festival-greeting": "Festive Brand Greeting",
    }
    label = fmt_labels.get(req.format, "Creative Video")
    lang_note = {
        "hi": "Hindi",
        "or": "Odia",
        "en": "English",
    }.get(req.language, "English")

    third = max(2, req.duration_seconds // 3)
    hook = f"Stop scrolling — discover {topic} like never before."
    vo = (
        f"{hook} Designed with precision and crafted to stand out, {topic} brings effortless impact "
        f"to every moment. Ready to experience the difference? Start today."
    )
    scenes = [
        StoryboardScene(
            scene_number=1,
            timing=f"0s–{third}s",
            visual_prompt=f"Dramatic macro opening shot introducing {topic}, {req.tone} studio lighting, shallow depth of field, smooth dolly-in, 4K commercial cinema",
            voiceover=hook,
            on_screen_text=f"Meet {topic[:36]}",
        ),
        StoryboardScene(
            scene_number=2,
            timing=f"{third}s–{third * 2}s",
            visual_prompt=f"Dynamic mid-shot showcasing {topic} in action, crisp motion tracking, rich color grading, {req.tone} atmosphere, premium commercial polish",
            voiceover=f"Crafted to elevate every detail of {topic} with unmistakable quality.",
            on_screen_text="Built to Stand Out",
        ),
        StoryboardScene(
            scene_number=3,
            timing=f"{third * 2}s–{req.duration_seconds}s",
            visual_prompt=f"Hero wide reveal of {topic} with soft rim light and clean brand-safe composition, slow pull-back finale, 4K HDR",
            voiceover="Experience it today and make every second unforgettable.",
            on_screen_text="Try Now →",
        ),
    ]
    return ScriptStoryboardResponse(
        title=f"{label}: {topic[:48]}",
        hook=hook,
        voiceover_script=vo,
        video_prompt=(
            f"Cinematic {req.tone} {label.lower()} showcasing {topic}. "
            f"Opens with a dramatic macro dolly-in, transitions into dynamic hero showcase with crisp studio rim lighting, "
            f"and finishes on a clean wide reveal. Ultra-sharp 4K commercial color grading, smooth camera motion."
        ),
        image_prompt=(
            f"Hero commercial key visual of {topic}, {req.tone} studio lighting, crisp composition, "
            f"shallow depth of field, ultra-detailed 8K advertising photography"
        ),
        scenes=scenes,
        engine=f"studio-template ({lang_note})",
    )


@router.post("/script-storyboard", response_model=ScriptStoryboardResponse)
async def generate_script_storyboard(
    request: ScriptStoryboardRequest,
) -> ScriptStoryboardResponse:
    """Generate a structured AI script, hook, voiceover, and shot-by-shot storyboard."""
    lang_map = {"en": "English", "hi": "Hindi (Devanagari)", "or": "Odia"}
    lang_name = lang_map.get(request.language, "English")

    try:
        llm = GroqLLMProvider()
        system_prompt = (
            "You are an elite commercial creative director for an AI video & audio studio. "
            "Produce a concise, high-impact script and 3-scene storyboard in JSON. "
            "Keep visual_prompt and video_prompt in vivid English cinematography language suitable for AI video/image models. "
            f"Write hook, voiceover_script, scene voiceover, and on_screen_text in {lang_name}."
        )
        user_prompt = (
            f"Topic / Product: {request.topic.strip()}\n"
            f"Format: {request.format}\n"
            f"Tone / Visual Style: {request.tone}\n"
            f"Target Duration: {request.duration_seconds} seconds\n"
            "Return 3 well-paced scenes covering Hook, Showcase, and Call-To-Action."
        )
        result = llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_model=_LLMScriptStoryboard,
        )
        if isinstance(result, _LLMScriptStoryboard):
            return ScriptStoryboardResponse(
                title=result.title,
                hook=result.hook,
                voiceover_script=result.voiceover_script,
                video_prompt=result.video_prompt,
                image_prompt=result.image_prompt,
                scenes=result.scenes,
                engine=f"groq ({llm.model})",
            )
    except Exception as exc:
        logger.warning("Groq script-storyboard unavailable, using studio template fallback: %s", exc)

    return _build_fallback_storyboard(request)


MAX_AUDIO_BYTES = 25 * 1024 * 1024  # 25 MB ceiling for music uploads
MAX_COVER_BYTES = 10 * 1024 * 1024  # 10 MB ceiling for cover art
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
ALLOWED_COVER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MUSIC_VIDEO_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
    "1:1": (720, 720),
}


def _probe_audio_duration(audio_path: Path, default_sec: float = 120.0) -> float:
    """Return audio duration in seconds via ffprobe (falling back cleanly if unavailable)."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return default_sec
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        val = float((res.stdout or "").strip())
        if val > 0:
            return val
    except Exception:
        pass
    return default_sec


@router.post("/music-video/compose")
async def compose_music_video(
    audio: UploadFile = File(...),
    cover_image: UploadFile | None = File(default=None),
    video_clip: UploadFile | None = File(default=None),
    aspect_ratio: str = Form(default="9:16"),
    start_sec: float = Form(default=0.0),
    duration_sec: float = Form(default=120.0),
    visualizer: bool = Form(default=True),
    current_user: UserDB = Depends(get_current_user),
) -> Response:
    """Compose a synced Music Video (MP4) up to 4 minutes (or full song when duration_sec=0)."""
    del current_user
    ffmpeg = _require_ffmpeg()

    if aspect_ratio not in MUSIC_VIDEO_DIMENSIONS:
        raise HTTPException(
            status_code=422,
            detail="Unsupported aspect_ratio. Supported: 9:16, 16:9, 1:1.",
        )
    if start_sec < 0 or start_sec > 600:
        raise HTTPException(status_code=422, detail="start_sec must be between 0 and 600.")
    if duration_sec != 0 and not (3.0 <= duration_sec <= 240.0):
        raise HTTPException(
            status_code=422,
            detail="duration_sec must be 0 (full song) or between 3 and 240 seconds.",
        )

    audio_ext = Path(audio.filename or "track.mp3").suffix.lower() or ".mp3"
    if audio_ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported audio format '{audio_ext}'. Supported: MP3, WAV, M4A, OGG, FLAC, AAC.",
        )
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=422, detail="Uploaded audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file exceeds the 25 MB limit.")

    width, height = MUSIC_VIDEO_DIMENSIONS[aspect_ratio]
    wave_h = max(120, int(height * 0.16))

    with tempfile.TemporaryDirectory(prefix="trelon_mv_") as tmp:
        tmp_dir = Path(tmp)
        audio_path = tmp_dir / f"music{audio_ext}"
        audio_path.write_bytes(audio_bytes)

        probed_total = _probe_audio_duration(audio_path, default_sec=120.0)
        remaining_audio = max(3.0, probed_total - start_sec)
        effective_duration = (
            min(240.0, remaining_audio)
            if duration_sec <= 0
            else min(duration_sec, remaining_audio, 240.0)
        )
        fade_out_start = max(0.0, effective_duration - 0.8)
        fps = 24 if effective_duration <= 60 else 20
        preset = "veryfast" if effective_duration <= 60 else "ultrafast"
        total_frames = max(24, int(round(effective_duration * fps)))

        output_path = tmp_dir / "music_video.mp4"
        cmd: list[str] = [ffmpeg, "-y"]

        # Input 0: Visual source (AI video clip, Cover Art image, or sleek Studio Canvas)
        if video_clip is not None:
            clip_path = await _read_validated_video(video_clip, tmp_dir)
            cmd.extend(["-stream_loop", "-1", "-i", str(clip_path)])
            bg_filter = (
                f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p[bg]"
            )
        elif cover_image is not None:
            img_ext = Path(cover_image.filename or "cover.png").suffix.lower() or ".png"
            if img_ext not in ALLOWED_COVER_EXTENSIONS:
                raise HTTPException(
                    status_code=422,
                    detail="Cover image must be JPEG, PNG, or WebP.",
                )
            img_bytes = await cover_image.read()
            if not img_bytes:
                raise HTTPException(status_code=422, detail="Uploaded cover image is empty.")
            if len(img_bytes) > MAX_COVER_BYTES:
                raise HTTPException(status_code=413, detail="Cover image exceeds the 10 MB limit.")
            cover_path = tmp_dir / f"cover{img_ext}"
            cover_path.write_bytes(img_bytes)
            cmd.extend(["-loop", "1", "-i", str(cover_path)])
            bg_filter = (
                f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},"
                f"zoompan=z='min(zoom+0.0002,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={total_frames}:s={width}x{height}:fps={fps},setsar=1,format=yuv420p[bg]"
            )
        else:
            cmd.extend(["-f", "lavfi", "-i", f"color=c=#0B1526:s={width}x{height}:r={fps}"])
            bg_filter = "[0:v]format=yuv420p[bg]"

        # Input 1: Trimmed Music Track
        cmd.extend(["-ss", f"{start_sec:.3f}", "-t", f"{effective_duration:.3f}", "-i", str(audio_path)])

        audio_filter = (
            f"[1:a]afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.8[aout]"
        )

        if visualizer:
            filter_complex = (
                f"{bg_filter};"
                f"[1:a]showwaves=s={width}x{wave_h}:mode=cline:rate={fps}:colors=0x38BDF8|0x818CF8,format=rgba[wave];"
                f"[bg][wave]overlay=0:{height - wave_h - 48}:shortest=1,format=yuv420p[vout];"
                f"{audio_filter}"
            )
            video_map = "[vout]"
        else:
            filter_complex = f"{bg_filter};{audio_filter}"
            video_map = "[bg]"

        cmd.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                video_map,
                "-map",
                "[aout]",
                "-t",
                f"{effective_duration:.3f}",
                "-shortest",
                "-c:v",
                "libx264",
                "-preset",
                preset,
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )

        _run_ffmpeg(cmd, tmp_dir)
        out_bytes = output_path.read_bytes()

    return Response(
        content=out_bytes,
        media_type="video/mp4",
        headers={
            "Content-Disposition": 'attachment; filename="trelon-music-video.mp4"',
            "Cache-Control": "no-store",
        },
    )
