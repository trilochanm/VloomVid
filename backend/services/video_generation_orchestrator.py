from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from backend.config import settings

from backend.agents.scene_planner import (
    ScenePlan,
)

from backend.services.scene_audio import (
    SceneAudioService,
)

from backend.services.scene_router import (
    RoutedScene,
    SceneRouter,
)

from backend.services.video_composer import (
    VideoComposer,
)

from backend.services.video_duration import (
    VideoDurationNormalizer,
)

from backend.services.video_service import (
    VideoService,
)

from backend.services.voiceover_service import (
    VoiceoverService,
)


class VideoGenerationOrchestratorError(
    RuntimeError
):
    """Raised when video orchestration fails."""


class VideoGenerationOrchestrator:
    """
    Coordinates the complete scene-generation pipeline.

    Responsibilities:

        ScenePlan
            ↓
        SceneRouter
            ↓
        VideoService
            ↓
        VideoDurationNormalizer
            ↓
        VoiceoverService
            ↓
        SceneAudioService
            ↓
        VideoComposer

    This class intentionally does NOT:

        - select video models
        - select video providers
        - implement LLM logic
        - implement TTS logic
        - implement FFmpeg logic

    Those responsibilities belong to their
    respective services.
    """

    def __init__(
        self,
        *,
        scene_router: SceneRouter | None = None,
        video_service: VideoService | None = None,
        voiceover_service: VoiceoverService | None = None,
        scene_audio_service: SceneAudioService | None = None,
        video_composer: VideoComposer | None = None,
        video_duration_normalizer: (
            VideoDurationNormalizer | None
        ) = None,
    ):

        # -----------------------------------------------------
        # Existing services
        # -----------------------------------------------------

        self.scene_router = (
            scene_router
            or SceneRouter()
        )

        self.video_service = (
            video_service
            or VideoService()
        )

        self.voiceover_service = (
            voiceover_service
            or VoiceoverService()
        )

        self.scene_audio_service = (
            scene_audio_service
            or SceneAudioService(
                voiceover_service=(
                    self.voiceover_service
                )
            )
        )

        self.video_composer = (
            video_composer
            or VideoComposer()
        )

        # -----------------------------------------------------
        # Video duration normalization
        #
        # This keeps scene duration deterministic even when
        # the selected video model supports only specific
        # native durations.
        # -----------------------------------------------------

        self.video_duration_normalizer = (
            video_duration_normalizer
            or VideoDurationNormalizer()
        )

        # -----------------------------------------------------
        # Output directory
        # -----------------------------------------------------

        self.output_dir = Path(
            settings.OUTPUT_DIR
        )

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    # =========================================================
    # GENERATE COMPLETE VIDEO
    # =========================================================

    def generate(
        self,
        plan: ScenePlan,
        *,
        language: str = "English",
        locale: str | None = None,
        gender: str | None = None,
        preferred_styles: tuple[str, ...] = (),
        budget: float | None = None,
        priority: str = "balanced",
        task_type: str = "general",
    ) -> str:
        """
        Execute a complete ScenePlan.

        Returns:
            Path to the final composed MP4.
        """

        if not isinstance(
            plan,
            ScenePlan,
        ):
            raise ValueError(
                "plan must be a ScenePlan."
            )

        if not plan.scenes:
            raise ValueError(
                "ScenePlan contains no scenes."
            )

        # -----------------------------------------------------
        # Resolve the voice ONCE for the complete video.
        #
        # This keeps the voice consistent across scenes.
        # -----------------------------------------------------

        selected_voice = (
            self.voiceover_service.resolve_voice(
                language=language,
                locale=locale,
                gender=gender,
                preferred_styles=(
                    preferred_styles
                ),
            )
        )

        # -----------------------------------------------------
        # Route all scenes first.
        #
        # This gives us a complete routing decision before
        # starting expensive generation.
        # -----------------------------------------------------

        routed_scenes = (
            self.scene_router.route_plan(
                plan.scenes,
                budget=budget,
                priority=priority,
                task_type=task_type,
            )
        )

        # -----------------------------------------------------
        # Generate each scene.
        # -----------------------------------------------------

        scene_paths: list[str] = []

        for routed_scene in routed_scenes:

            scene_path = (
                self._execute_scene(
                    routed_scene=routed_scene,
                    voice=selected_voice,
                    language=language,
                )
            )

            scene_paths.append(
                scene_path
            )

        # -----------------------------------------------------
        # Compose complete video.
        # -----------------------------------------------------

        final_filename = (
            f"video_final_"
            f"{uuid4().hex[:12]}.mp4"
        )

        final_path = (
            self.output_dir
            / final_filename
        )

        try:

            return self.video_composer.compose(
                scene_paths=scene_paths,
                output_path=final_path,
                expected_duration=(
                    plan.total_duration_seconds
                ),
            )

        except Exception as error:

            raise VideoGenerationOrchestratorError(
                "Final video composition failed: "
                f"{error}"
            ) from error

    # =========================================================
    # EXECUTE ONE SCENE
    # =========================================================

    def _execute_scene(
        self,
        *,
        routed_scene: RoutedScene,
        voice: str,
        language: str,
    ) -> str:
        """
        Generate, normalize and narrate one routed scene.

        Pipeline:

            Video generation
                ↓
            Duration normalization
                ↓
            Dynamic narration
                ↓
            Narrated scene
        """

        scene = routed_scene.scene
        model = routed_scene.model

        # -----------------------------------------------------
        # Generate raw video
        #
        # IMPORTANT:
        # We pass the exact model selected by SceneRouter.
        # VideoService therefore does not perform another
        # model-selection decision.
        # -----------------------------------------------------

        try:

            video_path = (
                self.video_service.generate(
                    prompt=scene.visual_prompt,
                    model=model,
                    duration_seconds=(
                        scene.duration_seconds
                    ),
                    priority="balanced",
                    requires_audio=(
                        scene.requirements.requires_audio
                    ),
                    requires_dialogue=(
                        scene.requirements.requires_dialogue
                    ),
                    requires_image_to_video=(
                        scene.requirements
                        .requires_image_to_video
                    ),
                    requires_reference_images=(
                        scene.requirements
                        .requires_reference_images
                    ),
                    preferred_resolution=(
                        scene.requirements
                        .preferred_resolution
                    ),
                )
            )

        except Exception as error:

            raise VideoGenerationOrchestratorError(
                f"Scene {scene.scene_number} "
                f"video generation failed using "
                f"{model.name}: {error}"
            ) from error

        # -----------------------------------------------------
        # Normalize video duration
        #
        # The video model may generate a longer native
        # duration than the ScenePlanner requested.
        #
        # Example:
        #
        #     Requested = 2s
        #     Kling     = 5.04s
        #     Result    = 2.00s
        #
        # This happens BEFORE narration so that the
        # audio layer works against the intended scene
        # duration.
        # -----------------------------------------------------

        normalized_filename = (
            f"scene_{scene.scene_number}_"
            f"normalized_{uuid4().hex[:8]}.mp4"
        )

        normalized_path = (
            self.output_dir
            / normalized_filename
        )

        try:

            video_path = (
                self.video_duration_normalizer.normalize(
                    video_path=video_path,
                    output_path=normalized_path,
                    target_duration=(
                        scene.duration_seconds
                    ),
                )
            )

        except Exception as error:

            raise VideoGenerationOrchestratorError(
                f"Scene {scene.scene_number} "
                "duration normalization failed: "
                f"{error}"
            ) from error

        # -----------------------------------------------------
        # No narration
        # -----------------------------------------------------

        if not scene.narration.strip():

            return str(video_path)

        # -----------------------------------------------------
        # Narrated output
        # -----------------------------------------------------

        narrated_filename = (
            f"scene_{scene.scene_number}_"
            f"narrated_{uuid4().hex[:8]}.mp4"
        )

        narrated_path = (
            self.output_dir
            / narrated_filename
        )

        # -----------------------------------------------------
        # Add dynamic voiceover
        # -----------------------------------------------------

        try:

            return (
                self.scene_audio_service.add_narration(
                    video_path=video_path,
                    narration_text=scene.narration,
                    output_path=narrated_path,
                    language=language,
                    voice=voice,
                    speed=1.0,
                )
            )

        except Exception as error:

            raise VideoGenerationOrchestratorError(
                f"Scene {scene.scene_number} "
                "narration failed: "
                f"{error}"
            ) from error

    # =========================================================
    # ROUTE ONLY
    # =========================================================

    def route_plan(
        self,
        plan: ScenePlan,
        *,
        budget: float | None = None,
        priority: str = "balanced",
        task_type: str = "general",
    ) -> list[RoutedScene]:
        """
        Route a ScenePlan without generating anything.

        Useful for:

            - cost previews
            - UI model-selection display
            - debugging
            - SaaS quotation screens
        """

        if not isinstance(
            plan,
            ScenePlan,
        ):
            raise ValueError(
                "plan must be a ScenePlan."
            )

        return self.scene_router.route_plan(
            plan.scenes,
            budget=budget,
            priority=priority,
            task_type=task_type,
        )

    # =========================================================
    # DESCRIBE ROUTING
    # =========================================================

    def describe_routes(
        self,
        routed_scenes: list[RoutedScene],
    ) -> list[str]:
        """
        Return human-readable routing information.
        """

        return [
            self.scene_router.describe(
                routed
            )
            for routed in routed_scenes
        ]