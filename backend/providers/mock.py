from pathlib import Path
import subprocess

from backend.providers.model import VideoModel


class MockVideoProvider:
    """
    Local mock video provider used for development
    and integration testing.

    It generates real MP4 files using the locally
    installed FFmpeg executable.

    No AI inference API is called.
    No fal.ai credits are consumed.
    """

    def __init__(
        self,
        model: VideoModel,
        ffmpeg_command: str = "ffmpeg",
    ):
        self.model = model
        self.ffmpeg_command = ffmpeg_command

    def generate(
        self,
        prompt: str,
        output_path: str,
        *,
        duration_seconds: float | None = None,
        image_path: str | None = None,
        generation_settings: dict | None = None,
        on_provider_request=None,
    ) -> str:
        """
        Generate a real test MP4.

        The video is intentionally simple:
        - generated locally
        - valid MP4 container
        - approximately requested duration
        - no external API
        """

        if not prompt or not prompt.strip():
            raise ValueError(
                "Prompt cannot be empty."
            )
        if image_path is not None and not Path(image_path).is_file():
            raise ValueError("The mock image input file does not exist.")

        output = Path(output_path)

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        # --------------------------------------------------
        # Determine test duration
        #
        # The executor currently doesn't pass duration
        # directly, so use a short default test clip.
        # --------------------------------------------------

        duration = duration_seconds or 3

        # --------------------------------------------------
        # FFmpeg command
        #
        # Generates a valid MP4 using a synthetic video
        # source. This is only for local testing.
        # --------------------------------------------------

        command = [
            self.ffmpeg_command,

            "-y",

            "-f",
            "lavfi",

            "-i",
            (
                "color="
                "c=gray:"
                "s=1280x720:"
                "r=30"
            ),

            "-t",
            str(duration),

            "-an",

            "-c:v",
            "libx264",

            "-pix_fmt",
            "yuv420p",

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

        except FileNotFoundError as error:

            raise RuntimeError(
                "FFmpeg was not found. "
                "Make sure FFmpeg is installed "
                "and available in PATH."
            ) from error

        if result.returncode != 0:

            raise RuntimeError(
                "FFmpeg failed to create mock video.\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}"
            )

        # --------------------------------------------------
        # Validate output
        # --------------------------------------------------

        if not output.exists():

            raise RuntimeError(
                "FFmpeg completed but the expected "
                f"output file was not created: {output}"
            )

        if output.stat().st_size == 0:

            raise RuntimeError(
                f"Generated video is empty: {output}"
            )

        return str(output)