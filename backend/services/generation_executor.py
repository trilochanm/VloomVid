from dataclasses import dataclass
from pathlib import Path

from backend.config import settings
from backend.providers.factory import VideoProviderFactory
from backend.services.generation_planner import (
    GenerationItem,
    GenerationPlan,
)


# ============================================================
# GENERATION RESULT
# ============================================================


@dataclass(frozen=True)
class GenerationResult:
    """
    Result of generating one scene.
    """

    scene_number: int
    model_name: str
    provider_name: str
    output_path: str
    duration_seconds: float
    estimated_cost: float


# ============================================================
# GENERATION EXECUTOR
# ============================================================


class GenerationExecutor:
    """
    Executes a GenerationPlan scene by scene.

    This class is responsible for execution only.

    It does NOT:
        - choose models
        - calculate model scores
        - create scripts
        - plan scenes

    Those responsibilities belong to other components.
    """

    def __init__(
        self,
        *,
        output_dir: str | None = None,
        provider_factory=VideoProviderFactory,
    ):
        self.output_dir = Path(
            output_dir
            or settings.OUTPUT_DIR
        )

        self.provider_factory = (
            provider_factory
        )

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    # ========================================================
    # EXECUTE COMPLETE PLAN
    # ========================================================

    def execute(
        self,
        plan: GenerationPlan,
    ) -> list[GenerationResult]:
        """
        Execute every scene in the generation plan.

        Returns:
            List of generated scene results.
        """

        if not plan.items:
            raise ValueError(
                "Generation plan contains no items."
            )

        results: list[GenerationResult] = []

        for item in plan.items:

            result = self._execute_item(
                item
            )

            results.append(
                result
            )

        return results

    # ========================================================
    # EXECUTE ONE SCENE
    # ========================================================

    def _execute_item(
        self,
        item: GenerationItem,
    ) -> GenerationResult:
        """
        Generate one video scene.
        """

        scene = item.scene
        model = item.model

        # ----------------------------------------------------
        # Output filename
        # ----------------------------------------------------

        filename = (
            f"scene_{scene.scene_number:03d}.mp4"
        )

        output_path = (
            self.output_dir
            / filename
        )

        # ----------------------------------------------------
        # Create provider
        # ----------------------------------------------------

        try:

            provider = (
                self.provider_factory.create(
                    model
                )
            )

        except Exception as error:

            raise RuntimeError(
                f"Failed to create provider for "
                f"scene {scene.scene_number}: "
                f"{error}"
            ) from error

        # ----------------------------------------------------
        # Build generation prompt
        # ----------------------------------------------------

        prompt = self._build_prompt(
            item
        )

        # ----------------------------------------------------
        # Generate
        # ----------------------------------------------------

        try:

            generated_path = (
                provider.generate(
                    prompt=prompt,
                    output_path=str(
                        output_path
                    ),
                )
            )

        except Exception as error:

            raise RuntimeError(
                f"Generation failed for "
                f"scene {scene.scene_number} "
                f"using {model.name}: "
                f"{error}"
            ) from error

        # ----------------------------------------------------
        # Validate returned path
        # ----------------------------------------------------

        if not generated_path:

            raise RuntimeError(
                f"Provider returned an empty "
                f"output path for scene "
                f"{scene.scene_number}."
            )

        return GenerationResult(
            scene_number=(
                scene.scene_number
            ),
            model_name=model.name,
            provider_name=model.provider,
            output_path=str(
                generated_path
            ),
            duration_seconds=(
                scene.duration_seconds
            ),
            estimated_cost=(
                item.estimated_cost
            ),
        )

    # ========================================================
    # BUILD PROMPT
    # ========================================================

    @staticmethod
    def _build_prompt(
        item: GenerationItem,
    ) -> str:
        """
        Build the actual generation prompt.

        The Scene Planner has already produced the
        visual prompt. We add useful production
        context without changing the model selection.
        """

        scene = item.scene

        prompt_parts = [
            scene.visual_prompt.strip(),
        ]

        if scene.camera_direction.strip():

            prompt_parts.append(
                "Camera direction: "
                + scene.camera_direction.strip()
            )

        if scene.narration.strip():

            prompt_parts.append(
                "Narration context: "
                + scene.narration.strip()
            )

        return "\n\n".join(
            prompt_parts
        )

    # ========================================================
    # DESCRIPTION
    # ========================================================

    @staticmethod
    def describe_results(
        results: list[GenerationResult],
    ) -> str:
        """
        Create a human-readable execution summary.
        """

        if not results:
            return "No scenes generated."

        lines = [
            "",
            "==============================",
            "GENERATION RESULTS",
            "==============================",
        ]

        total_cost = 0.0
        total_duration = 0.0

        for result in results:

            lines.append(
                f"Scene {result.scene_number}: "
                f"{result.model_name} "
                f"({result.provider_name}) | "
                f"{result.duration_seconds:.1f}s | "
                f"${result.estimated_cost:.2f}"
            )

            lines.append(
                f"  Output: "
                f"{result.output_path}"
            )

            total_cost += (
                result.estimated_cost
            )

            total_duration += (
                result.duration_seconds
            )

        lines.extend(
            [
                "------------------------------",
                f"Total duration: "
                f"{total_duration:.1f}s",
                f"Estimated cost: "
                f"${total_cost:.2f}",
                f"Scenes generated: "
                f"{len(results)}",
                "==============================",
            ]
        )

        return "\n".join(lines)