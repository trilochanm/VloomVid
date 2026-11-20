from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable


class VideoComposerError(RuntimeError):
    """Raised when video composition fails."""


class VideoComposer:
    """
    Composes multiple MP4 scene files into one final MP4.

    Responsibilities:
        - Validate input scenes.
        - Validate FFmpeg availability.
        - Preserve scene ordering.
        - Concatenate scenes.
        - Validate final output.
        - Verify final duration.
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

    def compose(
        self,
        scene_paths: Iterable[str | Path],
        output_path: str | Path,
        *,
        expected_duration: float | None = None,
    ) -> str:
        """
        Compose scene MP4 files into one final MP4.

        Args:
            scene_paths:
                Ordered scene video paths.

            output_path:
                Destination MP4 path.

            expected_duration:
                Optional expected total duration in seconds.

        Returns:
            Final MP4 path.
        """

        scenes = [
            Path(path)
            for path in scene_paths
        ]

        output = Path(output_path)

        self._validate_ffmpeg()
        self._validate_scenes(scenes)

        if expected_duration is not None:

            if expected_duration <= 0:
                raise VideoComposerError(
                    "Expected duration must be greater than zero."
                )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # Never use the final output itself as an input.
        for scene in scenes:
            if scene.resolve() == output.resolve():
                raise VideoComposerError(
                    "Output file cannot also be a scene input."
                )

        with tempfile.TemporaryDirectory(
            prefix="video_composer_"
        ) as temp_dir:

            concat_file = (
                Path(temp_dir)
                / "concat.txt"
            )

            self._create_concat_file(
                scenes=scenes,
                concat_file=concat_file,
            )

            self._run_ffmpeg(
                concat_file=concat_file,
                output=output,
            )

        self._validate_output(output)

        actual_duration = self.get_duration(
            output
        )

        if expected_duration is not None:

            tolerance = 0.10

            if abs(
                actual_duration
                - expected_duration
            ) > tolerance:

                raise VideoComposerError(
                    "Final video duration does not match "
                    "the expected duration. "
                    f"Expected={expected_duration:.2f}s, "
                    f"Actual={actual_duration:.2f}s."
                )

        return str(output)

    # =========================================================
    # FFmpeg validation
    # =========================================================

    def _validate_ffmpeg(self) -> None:
        """Verify that FFmpeg and FFprobe are available."""

        for command in (
            self.ffmpeg_command,
            self.ffprobe_command,
        ):

            if shutil.which(command) is None:

                raise VideoComposerError(
                    f"Required executable was not found: "
                    f"{command}"
                )

    # =========================================================
    # Scene validation
    # =========================================================

    @staticmethod
    def _validate_scenes(
        scenes: list[Path],
    ) -> None:

        if not scenes:
            raise VideoComposerError(
                "At least one scene is required."
            )

        for index, scene in enumerate(
            scenes,
            start=1,
        ):

            if not scene.exists():

                raise VideoComposerError(
                    f"Scene {index} does not exist: "
                    f"{scene}"
                )

            if not scene.is_file():

                raise VideoComposerError(
                    f"Scene {index} is not a file: "
                    f"{scene}"
                )

            if scene.stat().st_size == 0:

                raise VideoComposerError(
                    f"Scene {index} is empty: "
                    f"{scene}"
                )

    # =========================================================
    # Create FFmpeg concat file
    # =========================================================

    @staticmethod
    def _create_concat_file(
        *,
        scenes: list[Path],
        concat_file: Path,
    ) -> None:
        """
        Create an FFmpeg concat-demuxer input file.

        Paths are converted to forward-slash absolute paths
        and escaped according to FFmpeg concat syntax.
        """

        lines: list[str] = []

        for scene in scenes:

            resolved = (
                scene
                .resolve()
                .as_posix()
            )

            # Escape single quotes for FFmpeg concat syntax.
            escaped = resolved.replace(
                "'",
                r"'\''",
            )

            lines.append(
                f"file '{escaped}'"
            )

        concat_file.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

    # =========================================================
    # Run FFmpeg
    # =========================================================

    def _run_ffmpeg(
        self,
        *,
        concat_file: Path,
        output: Path,
    ) -> None:

        command = [
            self.ffmpeg_command,

            "-y",

            "-f",
            "concat",

            "-safe",
            "0",

            "-i",
            str(concat_file),

            "-c",
            "copy",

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

            raise VideoComposerError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        if result.returncode != 0:

            raise VideoComposerError(
                "FFmpeg composition failed.\n\n"
                f"Command:\n"
                f"{' '.join(command)}\n\n"
                f"STDOUT:\n"
                f"{result.stdout}\n\n"
                f"STDERR:\n"
                f"{result.stderr}"
            )

    # =========================================================
    # Output validation
    # =========================================================

    @staticmethod
    def _validate_output(
        output: Path,
    ) -> None:

        if not output.exists():

            raise VideoComposerError(
                "FFmpeg completed but the output "
                f"was not created: {output}"
            )

        if not output.is_file():

            raise VideoComposerError(
                f"Output is not a file: {output}"
            )

        if output.stat().st_size == 0:

            raise VideoComposerError(
                f"Output video is empty: {output}"
            )

    # =========================================================
    # FFprobe
    # =========================================================

    def get_duration(
        self,
        video_path: str | Path,
    ) -> float:
        """
        Return video duration in seconds.
        """

        video = Path(video_path)

        if not video.exists():

            raise VideoComposerError(
                f"Video does not exist: {video}"
            )

        command = [
            self.ffprobe_command,

            "-v",
            "error",

            "-show_entries",
            "format=duration",

            "-of",
            "json",

            str(video),
        ]

        try:

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:

            raise VideoComposerError(
                f"Unable to execute FFprobe: {error}"
            ) from error

        if result.returncode != 0:

            raise VideoComposerError(
                "FFprobe failed.\n"
                f"STDERR:\n{result.stderr}"
            )

        try:

            data = json.loads(
                result.stdout
            )

            duration = float(
                data["format"]["duration"]
            )

        except (
            KeyError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
        ) as error:

            raise VideoComposerError(
                "FFprobe returned an invalid "
                "duration response."
            ) from error

        if duration <= 0:

            raise VideoComposerError(
                f"Invalid video duration: {duration}"
            )

        return duration

    # =========================================================
    # Describe
    # =========================================================

    def describe(
        self,
        scene_paths: Iterable[str | Path],
        output_path: str | Path,
    ) -> str:

        scenes = [
            Path(path)
            for path in scene_paths
        ]

        lines = [
            "VIDEO COMPOSITION",
            "==================",
        ]

        for index, scene in enumerate(
            scenes,
            start=1,
        ):

            duration = self.get_duration(
                scene
            )

            lines.append(
                f"Scene {index}: "
                f"{duration:.2f}s | "
                f"{scene}"
            )

        lines.append(
            "------------------"
        )

        lines.append(
            f"Output: {output_path}"
        )

        return "\n".join(lines)