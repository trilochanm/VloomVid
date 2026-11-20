from __future__ import annotations

from pathlib import Path
import subprocess


from backend.services.voiceover_service import VoiceoverService


class SceneAudioError(RuntimeError):
    """Raised when scene audio processing fails."""


class SceneAudioService:
    """
    Generate narration for a video scene and combine
    the narration with the scene using FFmpeg.
    """

    def __init__(
        self,
        *,
        voiceover_service: VoiceoverService,
        ffmpeg_command: str = "ffmpeg",
    ):
        
        self.voiceover_service = voiceover_service
        self.ffmpeg_command = ffmpeg_command

    # =========================================================
    # PUBLIC API
    # =========================================================

    def add_narration(
        self,
        *,
        video_path: str | Path,
        narration_text: str,
        output_path: str | Path,
        language: str = "English",
        voice: str = "female",
        speed: float = 1.0,
    ) -> str:
        """
        Generate narration and attach it to a scene video.

        The existing video duration is authoritative.

        If narration is shorter than the video:
            silence is added to the end.

        If narration is longer than the video:
            narration is trimmed.

        Therefore the final narrated scene always
        preserves the original video duration.
        """

        # -----------------------------------------------------
        # Normalize paths
        # -----------------------------------------------------

        video = Path(video_path)
        output = Path(output_path)

        # -----------------------------------------------------
        # Validate input
        # -----------------------------------------------------

        self._validate_video(video)

        if not narration_text or not narration_text.strip():
            raise SceneAudioError(
                "Narration text cannot be empty."
            )

        if speed <= 0:
            raise SceneAudioError(
                f"Speech speed must be greater than 0. "
                f"Received: {speed}"
            )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        if video.resolve() == output.resolve():
            raise SceneAudioError(
                "Output video cannot be the same as "
                "the input video."
            )

        # -----------------------------------------------------
        # Get source video duration
        # -----------------------------------------------------

        duration = self._get_duration(video)

        print()
        print("=" * 60)
        print("SCENE AUDIO")
        print("=" * 60)
        print(f"Video      : {video}")
        print(f"Duration   : {duration:.3f}s")
        print(f"Language   : {language}")
        print(f"Voice      : {voice}")
        print(f"Speed      : {speed}")
        print(f"Narration  : {narration_text}")
        print("=" * 60)

        # -----------------------------------------------------
        # Temporary narration WAV
        # -----------------------------------------------------

        audio_path = (
            output.parent
            / f"{output.stem}_narration.wav"
        )

        if audio_path.exists():

            try:
                audio_path.unlink()

            except OSError as error:

                raise SceneAudioError(
                    f"Unable to remove old narration file: "
                    f"{audio_path}"
                ) from error

        # -----------------------------------------------------
        # Generate narration
        # -----------------------------------------------------

        print()
        print("Generating narration...")
        print(f"Audio output: {audio_path}")

        try:

            self.voiceover_service.generate(
                text=narration_text,
                output_path=audio_path,
                language=language,
                voice=voice,
                speed=speed,
                duration_seconds=duration,
            )

        except Exception as error:

            raise SceneAudioError(
                "Voiceover generation failed.\n"
                f"Language: {language}\n"
                f"Voice: {voice}\n"
                f"Error: {error}"
            ) from error

        # -----------------------------------------------------
        # Validate generated audio
        # -----------------------------------------------------

        self._validate_audio(audio_path)

        audio_duration = (
            self._get_audio_duration(
                audio_path
            )
        )

        print(
            f"Narration generated: "
            f"{audio_duration:.3f}s"
        )

        # -----------------------------------------------------
        # FFmpeg composition
        #
        # Video duration is authoritative.
        #
        # apad:
        #   Adds silence when narration is shorter.
        #
        # atrim:
        #   Prevents narration from exceeding video duration.
        #
        # asetpts:
        #   Resets audio timestamps.
        #
        # tpad:
        #   Ensures video remains available for the
        #   complete target duration.
        # -----------------------------------------------------

        command = [
            self.ffmpeg_command,

            "-y",

            # -------------------------------------------------
            # Input video
            # -------------------------------------------------

            "-i",
            str(video),

            # -------------------------------------------------
            # Input narration
            # -------------------------------------------------

            "-i",
            str(audio_path),

            # -------------------------------------------------
            # Video
            # -------------------------------------------------

            "-map",
            "0:v:0",

            # -------------------------------------------------
            # Audio
            # -------------------------------------------------

            "-map",
            "1:a:0",

            # -------------------------------------------------
            # Video codec
            # -------------------------------------------------

            "-c:v",
            "libx264",

            "-preset",
            "veryfast",

            # -------------------------------------------------
            # Audio codec
            # -------------------------------------------------

            "-c:a",
            "aac",

            "-b:a",
            "192k",

            # -------------------------------------------------
            # Audio processing
            #
            # Trim to the scene duration and then pad
            # with silence if necessary.
            # -------------------------------------------------

            "-af",
            (
                f"apad=whole_dur={duration:.6f},"
                f"atrim=duration={duration:.6f},"
                "asetpts=N/SR/TB"
            ),

            # -------------------------------------------------
            # Force final video duration to match the
            # normalized scene duration.
            # -------------------------------------------------

            "-t",
            f"{duration:.6f}",

            # -------------------------------------------------
            # MP4 optimization
            # -------------------------------------------------

            "-movflags",
            "+faststart",

            # -------------------------------------------------
            # Output
            # -------------------------------------------------

            str(output),
        ]

        # -----------------------------------------------------
        # Execute FFmpeg
        # -----------------------------------------------------

        try:

            print()
            print("=" * 60)
            print("FFMPEG COMMAND")
            print("=" * 60)
            print(" ".join(command))
            print("=" * 60)

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:

            raise SceneAudioError(
                f"Unable to execute FFmpeg: {error}"
            ) from error

        # -----------------------------------------------------
        # FFmpeg result
        # -----------------------------------------------------

        if result.returncode != 0:

            raise SceneAudioError(
                "FFmpeg scene-audio composition failed.\n"
                f"Return code: {result.returncode}\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}"
            )

        # -----------------------------------------------------
        # Validate output
        # -----------------------------------------------------

        if not output.exists():

            raise SceneAudioError(
                f"Output video was not created: {output}"
            )

        if output.stat().st_size == 0:

            raise SceneAudioError(
                f"Output video is empty: {output}"
            )

        # -----------------------------------------------------
        # Verify final streams
        # -----------------------------------------------------

        final_streams = (
            self._get_stream_info(output)
        )

        print()
        print("=" * 60)
        print("FINAL SCENE")
        print("=" * 60)
        print(f"Output: {output}")
        print(
            f"Size  : "
            f"{output.stat().st_size:,} bytes"
        )

        for stream in final_streams:

            print(
                f"Stream: "
                f"{stream.get('codec_type')} | "
                f"{stream.get('codec_name')} | "
                f"{stream.get('duration', 'unknown')}"
            )

        print("=" * 60)

        # -----------------------------------------------------
        # Verify video stream
        # -----------------------------------------------------

        has_video = any(
            stream.get("codec_type") == "video"
            for stream in final_streams
        )

        if not has_video:

            raise SceneAudioError(
                "Final output does not contain "
                "a video stream."
            )

        # -----------------------------------------------------
        # Verify audio stream
        # -----------------------------------------------------

        has_audio = any(
            stream.get("codec_type") == "audio"
            for stream in final_streams
        )

        if not has_audio:

            raise SceneAudioError(
                "Final output does not contain "
                "an audio stream."
            )

        # -----------------------------------------------------
        # Verify duration
        # -----------------------------------------------------

        final_duration = (
            self._get_duration(output)
        )

        tolerance = 0.10

        if abs(
            final_duration - duration
        ) > tolerance:

            raise SceneAudioError(
                "Narrated scene duration does not "
                "match source video duration. "
                f"Expected={duration:.3f}s, "
                f"Actual={final_duration:.3f}s."
            )

        print()
        print(
            f"Scene with narration created: "
            f"{output}"
        )

        print(
            f"Final scene duration: "
            f"{final_duration:.3f}s"
        )

        # -----------------------------------------------------
        # Keep WAV temporarily for debugging.
        # -----------------------------------------------------

        return str(output)
    
    # =========================================================
    # VIDEO VALIDATION
    # =========================================================

    @staticmethod
    def _validate_video(
        video: Path,
    ) -> None:

        if not video.exists():
            raise SceneAudioError(
                f"Video does not exist: {video}"
            )

        if not video.is_file():
            raise SceneAudioError(
                f"Video is not a file: {video}"
            )

        if video.stat().st_size == 0:
            raise SceneAudioError(
                f"Video is empty: {video}"
            )

    # =========================================================
    # AUDIO VALIDATION
    # =========================================================

    @staticmethod
    def _validate_audio(
        audio: Path,
    ) -> None:

        if not audio.exists():
            raise SceneAudioError(
                f"Narration audio was not created: {audio}"
            )

        if not audio.is_file():
            raise SceneAudioError(
                f"Narration path is not a file: {audio}"
            )

        if audio.stat().st_size == 0:
            raise SceneAudioError(
                f"Narration audio is empty: {audio}"
            )

    # =========================================================
    # VIDEO DURATION
    # =========================================================

    def _get_duration(
        self,
        video: Path,
    ) -> float:

        command = [
            "ffprobe",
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
                check=False,
            )

        except OSError as error:
            raise SceneAudioError(
                f"Unable to execute FFprobe: {error}"
            ) from error

        if result.returncode != 0:
            raise SceneAudioError(
                "FFprobe failed while reading video "
                "duration.\n"
                f"{result.stderr}"
            )

        try:
            duration = float(
                result.stdout.strip()
            )
        except ValueError as error:
            raise SceneAudioError(
                "FFprobe returned an invalid video duration.\n"
                f"Output: {result.stdout}"
            ) from error

        if duration <= 0:
            raise SceneAudioError(
                f"Invalid video duration: {duration}"
            )

        return duration

    # =========================================================
    # AUDIO DURATION
    # =========================================================

    def _get_audio_duration(
        self,
        audio: Path,
    ) -> float:

        command = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:
            raise SceneAudioError(
                f"Unable to execute FFprobe: {error}"
            ) from error

        if result.returncode != 0:
            raise SceneAudioError(
                "FFprobe failed while reading audio "
                "duration.\n"
                f"{result.stderr}"
            )

        try:
            duration = float(
                result.stdout.strip()
            )
        except ValueError as error:
            raise SceneAudioError(
                "FFprobe returned an invalid audio duration.\n"
                f"Output: {result.stdout}"
            ) from error

        if duration <= 0:
            raise SceneAudioError(
                f"Invalid audio duration: {duration}"
            )

        return duration

    # =========================================================
    # STREAM INFORMATION
    # =========================================================

    @staticmethod
    def _get_stream_info(
        media: Path,
    ) -> list[dict]:

        import json

        command = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,"
            "height,duration",
            "-of",
            "json",
            str(media),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )

        except OSError as error:
            raise SceneAudioError(
                f"Unable to execute FFprobe: {error}"
            ) from error

        if result.returncode != 0:
            raise SceneAudioError(
                "FFprobe failed while inspecting "
                "final media.\n"
                f"{result.stderr}"
            )

        try:
            data = json.loads(
                result.stdout
            )
        except json.JSONDecodeError as error:
            raise SceneAudioError(
                "Unable to parse FFprobe output.\n"
                f"{result.stdout}"
            ) from error

        streams = data.get("streams", [])

        if not streams:
            raise SceneAudioError(
                f"No media streams found in: {media}"
            )

        return streams