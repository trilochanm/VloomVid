from __future__ import annotations

import json
import subprocess
from pathlib import Path


class AudioComposerError(RuntimeError):
    """Raised when audio/video composition fails."""


class AudioComposer:
    """
    Adds an audio track to a video.

    Current responsibilities:
        - Validate video
        - Validate audio
        - Combine audio + video
        - Preserve video quality
        - Encode final audio as AAC
        - Validate final output
        - Verify duration
    """

    def __init__(
        self,
        ffmpeg_command: str = "ffmpeg",
        ffprobe_command: str = "ffprobe",
    ):
        self.ffmpeg_command = ffmpeg_command
        self.ffprobe_command = ffprobe_command

    # =========================================================
    # Public API
    # =========================================================

    def add_audio(
        self,
        video_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
    ) -> str:
        """
        Combine a video and an audio track.
        """

        video = Path(video_path)
        audio = Path(audio_path)
        output = Path(output_path)

        self._validate_file(
            video,
            "Video",
        )

        self._validate_file(
            audio,
            "Audio",
        )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if (
            video.resolve()
            == output.resolve()
        ):

            raise AudioComposerError(
                "Output cannot be the same file as the input video."
            )

        command = [
            self.ffmpeg_command,

            "-y",

            "-i",
            str(video),

            "-i",
            str(audio),

            "-map",
            "0:v:0",

            "-map",
            "1:a:0",

            "-c:v",
            "copy",

            "-c:a",
            "aac",

            "-b:a",
            "192k",

            "-shortest",

            "-movflags",
            "+faststart",

            str(output),
        ]

        try:

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:

            raise AudioComposerError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        if result.returncode != 0:

            raise AudioComposerError(
                "FFmpeg audio composition failed.\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}"
            )

        self._validate_file(
            output,
            "Final video",
        )

        return str(output)

    # =========================================================
    # Validation
    # =========================================================

    @staticmethod
    def _validate_file(
        path: Path,
        label: str,
    ) -> None:

        if not path.exists():

            raise AudioComposerError(
                f"{label} does not exist: {path}"
            )

        if not path.is_file():

            raise AudioComposerError(
                f"{label} is not a file: {path}"
            )

        if path.stat().st_size == 0:

            raise AudioComposerError(
                f"{label} is empty: {path}"
            )

    # =========================================================
    # Duration
    # =========================================================

    def get_duration(
        self,
        path: str | Path,
    ) -> float:

        file_path = Path(path)

        self._validate_file(
            file_path,
            "Media file",
        )

        command = [
            self.ffprobe_command,

            "-v",
            "error",

            "-show_entries",
            "format=duration",

            "-of",
            "json",

            str(file_path),
        ]

        try:

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:

            raise AudioComposerError(
                f"Unable to execute FFprobe: {error}"
            ) from error

        if result.returncode != 0:

            raise AudioComposerError(
                "FFprobe failed.\n"
                f"{result.stderr}"
            )

        try:

            data = json.loads(
                result.stdout
            )

            return float(
                data["format"]["duration"]
            )

        except (
            KeyError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
        ) as error:

            raise AudioComposerError(
                "Could not read media duration."
            ) from error