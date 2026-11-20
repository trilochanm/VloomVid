from dataclasses import dataclass

from backend.agents.scene_planner import VideoScene
from backend.providers.cost import VideoCostEstimator
from backend.providers.model import VideoModel
from backend.services.scene_router import (
    RoutedScene,
    SceneRouter,
)


@dataclass(frozen=True)
class GenerationItem:
    """
    Generation information for one scene.
    """

    scene: VideoScene
    model: VideoModel
    estimated_cost: float


@dataclass(frozen=True)
class GenerationPlan:
    """
    Complete generation plan for a video.
    """

    items: list[GenerationItem]
    total_duration_seconds: float
    estimated_total_cost: float


class GenerationPlanner:
    """
    Creates a generation plan without actually
    generating any video.
    """

    def __init__(
        self,
        *,
        scene_router: SceneRouter | None = None,
        cost_estimator: VideoCostEstimator | None = None,
    ):
        self.scene_router = (
            scene_router
            or SceneRouter()
        )

        self.cost_estimator = (
            cost_estimator
            or VideoCostEstimator()
        )

    def create_plan(
        self,
        scenes: list[VideoScene],
        *,
        budget: float | None = None,
        priority: str = "balanced",
        task_type: str = "general",
    ) -> GenerationPlan:
        """
        Create a generation plan for all scenes.

        No video generation occurs here.
        """

        if not scenes:
            raise ValueError(
                "Scenes cannot be empty."
            )

        routed_scenes = (
            self.scene_router.route_plan(
                scenes,
                budget=budget,
                priority=priority,
                task_type=task_type,
            )
        )

        items = []

        total_duration = 0.0
        total_cost = 0.0

        for routed in routed_scenes:

            scene = routed.scene
            model = routed.model

            cost = (
                self.cost_estimator.estimate(
                    model,
                    duration_seconds=(
                        scene.duration_seconds
                    ),
                )
            )

            item = GenerationItem(
                scene=scene,
                model=model,
                estimated_cost=cost,
            )

            items.append(item)

            total_duration += (
                scene.duration_seconds
            )

            total_cost += cost

        # ------------------------------------------
        # Budget validation
        # ------------------------------------------

        if (
            budget is not None
            and total_cost > budget
        ):
            raise ValueError(
                "Estimated generation cost "
                f"${total_cost:.2f} exceeds "
                f"the budget of ${budget:.2f}."
            )

        return GenerationPlan(
            items=items,
            total_duration_seconds=(
                total_duration
            ),
            estimated_total_cost=(
                total_cost
            ),
        )

    @staticmethod
    def describe(
        plan: GenerationPlan,
    ) -> str:
        """
        Return a human-readable generation plan.
        """

        lines = [
            "",
            "==============================",
            "GENERATION PLAN",
            "==============================",
        ]

        for item in plan.items:

            scene = item.scene
            model = item.model

            lines.append(
                f"Scene {scene.scene_number}: "
                f"{scene.duration_seconds:.1f}s | "
                f"{model.name} ({model.provider}) | "
                f"${item.estimated_cost:.2f}"
            )

        lines.extend(
            [
                "------------------------------",
                f"Total duration: "
                f"{plan.total_duration_seconds:.1f}s",
                f"Estimated cost: "
                f"${plan.estimated_total_cost:.2f}",
                "==============================",
            ]
        )

        return "\n".join(lines)