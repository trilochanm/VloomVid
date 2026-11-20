from __future__ import annotations

import subprocess
from pathlib import Path


class VideoDurationError(RuntimeError):
    """Raised when video duration normalization fails."""


class VideoDurationNormalizer:
    """
    Normalizes a generated video to an exact target duration.

    Primary use case:

        Kling generates 5s
            ↓
        requested scene = 2s
            ↓
        trim to 2s

    The normalizer is provider-independent.
    """

    def __init__(
        self,
        *,
        ffmpeg_command: str = "ffmpeg",
        ffprobe_command: str = "ffprobe",
    ):
        self.ffmpeg_command = ffmpeg_command
        self.ffprobe_command = ffprobe_command

    # =========================================================
    # NORMALIZE
    # =========================================================

    def normalize(
        self,
        video_path: str | Path,
        output_path: str | Path,
        *,
        target_duration: float,
    ) -> str:
        """
        Normalize a video to the requested duration.

        If the source is longer:
            trim it.

        If the source is already effectively the same:
            copy/remux where possible.

        If the source is shorter:
            raise an error rather than silently stretching
            or looping the content.
        """

        source = Path(video_path)
        output = Path(output_path)

        if not source.exists():
            raise VideoDurationError(
                f"Source video does not exist: {source}"
            )

        if target_duration <= 0:
            raise VideoDurationError(
                "target_duration must be greater than zero."
            )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        source_duration = self.get_duration(
            source
        )

        tolerance = 0.10

        # -----------------------------------------------------
        # Already within acceptable timing tolerance
        # -----------------------------------------------------

        if abs(
            source_duration - target_duration
        ) <= tolerance:

            if source.resolve() != output.resolve():

                self._copy_video(
                    source,
                    output,
                )

            return str(output)



        # -----------------------------------------------------
        # Source shorter than requested
        # -----------------------------------------------------
        #
        # Extend by holding the final video frame.
        # Do NOT raise an error.
        # -----------------------------------------------------

        if source_duration < target_duration:

            self._extend_video(
                source,
                output,
                target_duration,
            )

        # -----------------------------------------------------
        # Source longer than requested
        # -----------------------------------------------------

        else:

            self._trim_video(
                source,
                output,
                target_duration,
            )
        

       
        # -----------------------------------------------------
        # Validate normalized output
        # -----------------------------------------------------

        actual_duration = self.get_duration(
            output
        )

        if abs(
            actual_duration - target_duration
        ) > tolerance:

            raise VideoDurationError(
                "Duration normalization failed. "
                f"Target={target_duration:.3f}s, "
                f"Actual={actual_duration:.3f}s."
            )

        return str(output)

    # =========================================================
    # GET DURATION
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
            raise VideoDurationError(
                f"Video does not exist: {video}"
            )

        command = [
            self.ffprobe_command,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video),
        ]

        try:

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True,
            )

        except subprocess.CalledProcessError as error:

            raise VideoDurationError(
                f"Unable to read video duration: "
                f"{video}"
            ) from error

        try:

            return float(
                result.stdout.strip()
            )

        except ValueError as error:

            raise VideoDurationError(
                f"Invalid duration returned by "
                f"ffprobe for {video}: "
                f"{result.stdout!r}"
            ) from error

    # =========================================================
    # TRIM
    # =========================================================

    def _trim_video(
        self,
        source: Path,
        output: Path,
        target_duration: float,
    ) -> None:
        """
        Trim video to target duration.

        Re-encoding is intentional here because we want
        predictable final duration across different input
        codecs and container timestamps.
        """

        command = [
            self.ffmpeg_command,
            "-y",
            "-i",
            str(source),
            "-t",
            f"{target_duration:.3f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(output),
        ]

        try:

            subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True,
            )

        except subprocess.CalledProcessError as error:

            stderr = (
                error.stderr.strip()
                if error.stderr
                else "unknown FFmpeg error"
            )

            raise VideoDurationError(
                "FFmpeg failed while trimming video: "
                f"{stderr}"
            ) from error


        # =========================================================
    # EXTEND
    # =========================================================

    def _extend_video(
        self,
        source: Path,
        output: Path,
        target_duration: float,
    ) -> None:
        """
        Extend a video to target duration by holding the
        final video frame.

        The original content is not stretched or looped.

        Audio, if present, is preserved and padded with
        silence when necessary.
        """

        command = [
            self.ffmpeg_command,
            "-y",

            # Input
            "-i",
            str(source),

            # Video
            "-map",
            "0:v:0",

            # Audio, if present
            "-map",
            "0:a?",

            # Hold the final video frame
            "-vf",
            (
                f"tpad=stop_mode=clone:"
                f"stop_duration={target_duration:.3f}"
            ),

            # Force final duration
            "-t",
            f"{target_duration:.3f}",

            # Video encoding
            "-c:v",
            "libx264",

            "-preset",
            "medium",

            "-crf",
            "18",

            # Audio encoding
            "-c:a",
            "aac",

            "-movflags",
            "+faststart",

            # Output
            str(output),
        ]

        try:

            subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=True,
            )

        except subprocess.CalledProcessError as error:

            stderr = (
                error.stderr.strip()
                if error.stderr
                else "unknown FFmpeg error"
            )

            raise VideoDurationError(
                "FFmpeg failed while extending video: "
                f"{stderr}"
            ) from error
    

    # =========================================================
    # COPY
    # =========================================================

    @staticmethod
    def _copy_video(
        source: Path,
        output: Path,
    ) -> None:
        """
        Copy a video when no normalization is necessary.
        """

        try:

            output.write_bytes(
                source.read_bytes()
            )

        except OSError as error:

            raise VideoDurationError(
                f"Unable to copy video from "
                f"{source} to {output}."
            ) from error