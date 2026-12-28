from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.config import settings
from backend.services.logo_overlay_service import (
    LogoOverlayService,
    get_logo_upload_dir,
    normalize_logo_position,
    resolve_brand_logo_path,
)


def test_normalize_logo_position():
    assert normalize_logo_position(None) == "top-right"
    assert normalize_logo_position("bottom-left") == "bottom-left"
    assert normalize_logo_position(" TOP-LEFT ") == "top-left"
    with pytest.raises(ValueError, match="Unsupported brand_logo_position"):
        normalize_logo_position("center")


def test_resolve_brand_logo_path_rejects_traversal_and_missing(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "OUTPUT_DIR", str(tmp_path))
    logo_dir = get_logo_upload_dir()
    logo_dir.mkdir(parents=True, exist_ok=True)
    valid_id = "a" * 32 + ".png"
    logo_file = logo_dir / valid_id
    logo_file.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    assert resolve_brand_logo_path(valid_id) == logo_file.resolve()

    with pytest.raises(ValueError, match="Invalid brand_logo_id format"):
        resolve_brand_logo_path("../secret.png")

    with pytest.raises(ValueError, match="not found"):
        resolve_brand_logo_path("b" * 32 + ".png")


def test_logo_overlay_service_builds_valid_ffmpeg_command_and_replaces_video(
    tmp_path: Path, monkeypatch
):
    video = tmp_path / "clip.mp4"
    logo = tmp_path / "logo.png"
    video.write_bytes(b"original-video-bytes")
    logo.write_bytes(b"\x89PNG\r\n\x1a\nlogo-bytes")

    calls: list[list[str]] = []

    def fake_run(cmd, capture_output=True, text=True, check=False):
        calls.append(cmd)
        if cmd[0] == "ffprobe":
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps({"streams": [{"width": 1280, "height": 720}]}),
                stderr="",
            )
        # Simulate ffmpeg writing the composited temp output file
        out_path = Path(cmd[-1])
        out_path.write_bytes(b"branded-video-bytes")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr("backend.services.logo_overlay_service.subprocess.run", fake_run)

    result_path = LogoOverlayService().apply_logo(
        video,
        logo,
        position="bottom-right",
        opacity=0.85,
    )

    assert result_path == str(video)
    assert video.read_bytes() == b"branded-video-bytes"
    assert len(calls) == 2

    ffmpeg_cmd = calls[1]
    assert "-map" in ffmpeg_cmd
    assert "0:a?" in ffmpeg_cmd
    assert "copy" in ffmpeg_cmd
    filter_idx = ffmpeg_cmd.index("-filter_complex") + 1
    flt = ffmpeg_cmd[filter_idx]
    assert "force_original_aspect_ratio=decrease" in flt
    assert "overlay=main_w-overlay_w-" in flt
    assert "main_h-overlay_h-" in flt
    assert "colorchannelmixer=aa=0.85" in flt
