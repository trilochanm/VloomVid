from dataclasses import dataclass
from typing import Optional

from backend.agents.scene_planner import (
    VideoScene,
)
from backend.providers.model import (
    VideoModel,
)
from backend.providers.router import (
    VideoModelRouter,
)


@dataclass(frozen=True)
class RoutedScene:
    """
    Result of routing one video scene.

    Contains the original scene together with
    the video model selected for generation.
    """

    scene: VideoScene
    model: VideoModel


class SceneRouter:
    """
    Connects the AI Scene Planner with the
    existing VideoModelRouter.

    The Scene Planner describes requirements.

    The VideoModelRouter decides which model
    should generate the scene.
    """

    def __init__(
        self,
        router: Optional[VideoModelRouter] = None,
    ):
        self.router = (
            router
            or VideoModelRouter()
        )

    # ==================================================
    # ROUTE ONE SCENE
    # ==================================================

    def route_scene(
        self,
        scene: VideoScene,
        *,
        budget: Optional[float] = None,
        priority: str = "balanced",
        task_type: str = "general",
    ) -> RoutedScene:
        """
        Select the best video model for one scene.

        Args:
            scene:
                VideoScene produced by Scene Planner.

            budget:
                Optional maximum scene-generation
                budget in USD.

            priority:
                Routing strategy.

            task_type:
                Type of video task.

        Returns:
            RoutedScene.
        """

        if not isinstance(
            scene,
            VideoScene,
        ):
            raise ValueError(
                "scene must be a VideoScene."
            )

        requirements = (
            scene.requirements
        )

        # ------------------------------------------
        # Scene duration
        # ------------------------------------------

        duration = (
            scene.duration_seconds
        )

        # ------------------------------------------
        # Build router arguments
        # ------------------------------------------

        router_kwargs = {
            "duration_seconds": duration,

            "requires_image_to_video": (
                requirements
                .requires_image_to_video
            ),

            "requires_audio": (
                requirements
                .requires_audio
            ),

            "requires_dialogue": (
                requirements
                .requires_dialogue
            ),

            "requires_reference_images": (
                requirements
                .requires_reference_images
            ),

            "preferred_resolution": (
                requirements
                .preferred_resolution
            ),

            "priority": priority,

            "task_type": task_type,
        }

        # ------------------------------------------
        # Budget is optional.
        #
        # This is important because a scene may
        # be routed without a user-defined budget.
        # ------------------------------------------

        if budget is not None:
            router_kwargs["budget"] = budget

        # ------------------------------------------
        # Select model
        # ------------------------------------------

        model = self.router.select_model(
            **router_kwargs
        )

        return RoutedScene(
            scene=scene,
            model=model,
        )

    # ==================================================
    # ROUTE COMPLETE PLAN
    # ==================================================

    def route_plan(
        self,
        scenes: list[VideoScene],
        *,
        budget: Optional[float] = None,
        priority: str = "balanced",
        task_type: str = "general",
    ) -> list[RoutedScene]:
        """
        Route every scene in a ScenePlan.

        If a total budget is supplied, it is treated
        as a maximum budget for each scene at this
        stage.

        Later we can implement intelligent budget
        allocation across the complete video.
        """

        if not scenes:
            raise ValueError(
                "Scene list cannot be empty."
            )

        routed_scenes = []

        for scene in scenes:

            routed = self.route_scene(
                scene,
                budget=budget,
                priority=priority,
                task_type=task_type,
            )

            routed_scenes.append(
                routed
            )

        return routed_scenes

    # ==================================================
    # DISPLAY ROUTING
    # ==================================================

    @staticmethod
    def describe(
        routed: RoutedScene,
    ) -> str:
        """
        Create a human-readable routing summary.
        """

        scene = routed.scene
        model = routed.model

        return (
            f"Scene {scene.scene_number}: "
            f"{scene.duration_seconds:.1f}s → "
            f"{model.name} "
            f"({model.provider})"
        )