import json

from groq import Groq
from pydantic import BaseModel, ConfigDict, Field

from backend.config import settings
from backend.agents.script_agent import VideoScript


# ============================================================
# SCENE REQUIREMENTS
# ============================================================


class SceneRequirements(BaseModel):
    """
    Technical capabilities required by a scene.

    The Model Router will use these requirements later
    to select the most suitable video model.
    """

    model_config = ConfigDict(
        extra="forbid"
    )

    requires_image_to_video: bool = Field(
        description=(
            "Whether the scene requires an input "
            "image to generate the video."
        )
    )

    requires_audio: bool = Field(
        description=(
            "Whether the generated scene needs "
            "audio."
        )
    )

    requires_dialogue: bool = Field(
        description=(
            "Whether the scene contains spoken "
            "character dialogue."
        )
    )

    requires_reference_images: bool = Field(
        description=(
            "Whether reference images are needed "
            "for visual consistency."
        )
    )

    preferred_resolution: str = Field(
        description=(
            "Preferred output resolution such as "
            "1080p or 4K."
        )
    )


# ============================================================
# VIDEO SCENE
# ============================================================


class VideoScene(BaseModel):
    """
    A single production scene.
    """

    model_config = ConfigDict(
        extra="forbid"
    )

    scene_number: int = Field(
        ge=1,
        description="Sequential scene number."
    )

    start_time_seconds: float = Field(
        ge=0,
        description="Scene start time."
    )

    end_time_seconds: float = Field(
        gt=0,
        description="Scene end time."
    )

    duration_seconds: float = Field(
        gt=0,
        description="Scene duration."
    )

    objective: str = Field(
        description=(
            "Purpose of the scene within the "
            "overall video."
        )
    )

    narration: str = Field(
        description=(
            "Voiceover narration spoken during "
            "the scene."
        )
    )

    visual_prompt: str = Field(
        description=(
            "Detailed text-to-video or "
            "image-to-video generation prompt."
        )
    )

    camera_direction: str = Field(
        description=(
            "Camera movement, framing and "
            "cinematic direction."
        )
    )

    transition: str = Field(
        description=(
            "Transition into the next scene."
        )
    )

    requirements: SceneRequirements = Field(
        description=(
            "Technical requirements for selecting "
            "a video generation model."
        )
    )


# ============================================================
# SCENE PLAN
# ============================================================


class ScenePlan(BaseModel):
    """
    Complete scene-by-scene production plan.
    """

    model_config = ConfigDict(
        extra="forbid"
    )

    title: str = Field(
        description="Title of the video."
    )

    total_duration_seconds: float = Field(
        gt=0,
        description=(
            "Total planned duration of the video."
        )
    )

    visual_style: str = Field(
        description=(
            "Overall visual style of the video."
        )
    )

    scenes: list[VideoScene] = Field(
        min_length=1,
        description=(
            "Ordered list of production scenes."
        )
    )


# ============================================================
# SCENE PLANNER ERROR
# ============================================================


class ScenePlannerError(Exception):
    """
    Raised when the Scene Planner cannot
    produce a valid scene plan.
    """


# ============================================================
# SCENE PLANNER
# ============================================================


class ScenePlanner:
    """
    AI agent responsible for transforming a
    structured VideoScript into a production-ready
    scene plan.
    """

    SYSTEM_PROMPT = """
You are the Scene Planner Agent inside a
professional AI video production platform.

Your job is to transform a structured video
script into a detailed scene-by-scene production
plan.

The output will later be processed by a Model
Router and video-generation providers.

IMPORTANT ARCHITECTURE RULE:

You do NOT choose a specific AI video model.

Do NOT mention Wan, Kling, Ovi, Veo, Seedance,
Hugging Face, fal.ai or any other provider.

Instead describe the technical capabilities
that each scene requires.

For every scene provide:

- scene number
- start time
- end time
- duration
- scene objective
- narration
- detailed visual prompt
- camera direction
- transition
- technical requirements

TECHNICAL REQUIREMENTS:

Determine whether the scene requires:

1. image-to-video
2. audio
3. character dialogue
4. reference images
5. preferred resolution

SCENE DESIGN RULES:

- Cover the entire requested video duration.
- Do not create overlapping scenes.
- Scenes must be sequential.
- Scene start/end times must make sense.
- Scene duration must equal:
  end_time - start_time.
- Keep narration appropriate for the scene duration.
- Visual prompts must be specific enough for
  a video-generation model.
- Include subject, environment, action,
  composition, lighting and visual style
  where appropriate.
- Camera direction should describe useful
  cinematic movement or framing.
- Keep transitions practical.
- Preserve the script's message and CTA.
- Do not invent unsupported business facts.
- Do not add unnecessary scenes.
- Keep the visual style consistent across scenes.
"""


    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
    ):
        """
        Initialize the Scene Planner.
        """

        self.api_key = (
            api_key
            or settings.GROQ_API_KEY
        )

        self.model = (
            model
            or settings.GROQ_MODEL
        )

        if not self.api_key:
            raise ScenePlannerError(
                "GROQ_API_KEY is not configured."
            )

        self.client = Groq(
            api_key=self.api_key
        )

    # ========================================================
    # PLAN
    # ========================================================

    def plan(
        self,
        script: VideoScript,
    ) -> ScenePlan:
        """
        Transform a VideoScript into a ScenePlan.
        """

        if not isinstance(
            script,
            VideoScript,
        ):
            raise ValueError(
                "script must be a VideoScript."
            )

        # ----------------------------------------------------
        # Convert script to JSON
        # ----------------------------------------------------

        script_json = (
            script.model_dump_json(
                indent=2
            )
        )

        # ----------------------------------------------------
        # User prompt
        # ----------------------------------------------------

        user_prompt = f"""
Create a complete production scene plan
from the following structured video script.

VIDEO SCRIPT:

{script_json}

The planned scene durations must cover
exactly the requested video duration:

{script.estimated_duration_seconds} seconds.

Create practical scenes suitable for AI
video generation.
"""

        # ----------------------------------------------------
        # Generate JSON schema
        # ----------------------------------------------------

        schema = (
            ScenePlan
            .model_json_schema()
        )

        # ----------------------------------------------------
        # Groq strict structured-output requirement
        # ----------------------------------------------------

        self._make_schema_strict(
            schema
        )

        # ----------------------------------------------------
        # Groq request
        # ----------------------------------------------------

        try:

            response = (
                self.client
                .chat
                .completions
                .create(
                    model=self.model,

                    messages=[
                        {
                            "role": "system",
                            "content": (
                                self.SYSTEM_PROMPT
                            ),
                        },
                        {
                            "role": "user",
                            "content": user_prompt,
                        },
                    ],

                    temperature=0.3,

                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "scene_plan",
                            "strict": True,
                            "schema": schema,
                        },
                    },
                )
            )

        except Exception as error:

            raise ScenePlannerError(
                "Groq Scene Planner request failed: "
                f"{error}"
            ) from error

        # ----------------------------------------------------
        # Extract content
        # ----------------------------------------------------

        try:

            content = (
                response
                .choices[0]
                .message
                .content
            )

        except (
            AttributeError,
            IndexError,
            TypeError,
        ) as error:

            raise ScenePlannerError(
                "Groq returned an unexpected "
                "Scene Planner response."
            ) from error

        if not content:

            raise ScenePlannerError(
                "Scene Planner returned empty output."
            )

        # ----------------------------------------------------
        # Parse JSON
        # ----------------------------------------------------

        try:

            data = json.loads(
                content
            )

        except json.JSONDecodeError as error:

            raise ScenePlannerError(
                "Scene Planner returned invalid JSON."
            ) from error

        # ----------------------------------------------------
        # Validate
        # ----------------------------------------------------

        try:

            plan = (
                ScenePlan
                .model_validate(data)
            )

        except Exception as error:

            raise ScenePlannerError(
                "Scene Planner output failed "
                "schema validation."
            ) from error

        # ----------------------------------------------------
        # Application-level validation
        # ----------------------------------------------------

        self._validate_plan(
            plan=plan,
            expected_duration=(
                script.estimated_duration_seconds
            ),
        )

        return plan

    # ========================================================
    # STRICT SCHEMA
    # ========================================================

    @staticmethod
    def _make_schema_strict(
        schema: dict,
    ) -> None:
        """
        Recursively configure every JSON object
        for Groq strict structured output.

        Every object must contain:

            additionalProperties: false
        """

        if not isinstance(
            schema,
            dict,
        ):
            return

        # ----------------------------------------------
        # Current object
        # ----------------------------------------------

        if schema.get("type") == "object":

            schema[
                "additionalProperties"
            ] = False

        # ----------------------------------------------
        # Properties
        # ----------------------------------------------

        properties = schema.get(
            "properties"
        )

        if isinstance(
            properties,
            dict,
        ):

            for property_schema in (
                properties.values()
            ):

                ScenePlanner._make_schema_strict(
                    property_schema
                )

        # ----------------------------------------------
        # Items
        # ----------------------------------------------

        items = schema.get(
            "items"
        )

        if isinstance(
            items,
            dict,
        ):

            ScenePlanner._make_schema_strict(
                items
            )

        # ----------------------------------------------
        # Definitions
        # ----------------------------------------------

        definitions = schema.get(
            "$defs"
        )

        if isinstance(
            definitions,
            dict,
        ):

            for definition in (
                definitions.values()
            ):

                ScenePlanner._make_schema_strict(
                    definition
                )

        # ----------------------------------------------
        # AnyOf
        # ----------------------------------------------

        any_of = schema.get(
            "anyOf"
        )

        if isinstance(
            any_of,
            list,
        ):

            for item in any_of:

                ScenePlanner._make_schema_strict(
                    item
                )

    # ========================================================
    # VALIDATE PLAN
    # ========================================================
    # ========================================================
    # VALIDATE PLAN
    # ========================================================

    @staticmethod
    def _normalize_scene_durations(
        scenes: list[VideoScene],
        expected_duration: float,
    ) -> None:
        """
        Normalize scene durations so their total is exactly
        the requested video duration.

        The LLM proposes the scene structure and approximate
        durations. The application owns the final timing.

        Strategy:
        1. Validate every scene duration.
        2. Scale durations proportionally to the requested total.
        3. Round to two decimal places.
        4. Correct the final scene for any rounding remainder.
        5. Recalculate sequential start/end timestamps.
        """

        if not scenes:
            raise ScenePlannerError(
                "Scene plan contains no scenes."
            )

        expected_duration = float(expected_duration)

        if expected_duration <= 0:
            raise ScenePlannerError(
                "Expected video duration must be greater than zero."
            )

        # A one-second minimum keeps generated scenes practical.
        minimum_scene_duration = 1.0

        if expected_duration < (
            len(scenes) * minimum_scene_duration
        ):
            raise ScenePlannerError(
                "Requested video duration is too short for "
                f"{len(scenes)} scenes. "
                f"Minimum required duration is "
                f"{len(scenes) * minimum_scene_duration:.2f}s."
            )

        # --------------------------------------------------------
        # Validate source durations
        # --------------------------------------------------------

        source_durations: list[float] = []

        for index, scene in enumerate(
            scenes,
            start=1,
        ):
            try:
                duration = float(
                    scene.duration_seconds
                )
            except (
                TypeError,
                ValueError,
            ) as error:
                raise ScenePlannerError(
                    f"Scene {index} has an invalid duration."
                ) from error

            if duration <= 0:
                raise ScenePlannerError(
                    f"Scene {index} has a non-positive duration."
                )

            source_durations.append(duration)

        source_total = sum(source_durations)

        if source_total <= 0:
            raise ScenePlannerError(
                "Scene durations must have a positive total."
            )

        # --------------------------------------------------------
        # Proportional normalization
        # --------------------------------------------------------
        #
        # This is safer than blindly adding/subtracting the entire
        # difference from the final scene. If the LLM produces
        # 5+7+6+5+8 = 31s for a 30s request, all scenes retain
        # approximately the same relative timing.
        # --------------------------------------------------------

        scale = expected_duration / source_total

        normalized: list[float] = [
            duration * scale
            for duration in source_durations
        ]

        # Enforce the minimum duration after scaling.
        normalized = [
            max(
                minimum_scene_duration,
                duration,
            )
            for duration in normalized
        ]

        # --------------------------------------------------------
        # If minimum-duration enforcement changed the total,
        # distribute the remaining duration across scenes that
        # can safely absorb it.
        # --------------------------------------------------------

        normalized_total = sum(normalized)

        if normalized_total > expected_duration + 0.01:
            # This normally means the requested duration is too
            # short after applying the minimum scene duration.
            raise ScenePlannerError(
                "Unable to normalize scene durations while "
                "maintaining the minimum scene duration. "
                f"Requested={expected_duration:.2f}s, "
                f"Minimum required="
                f"{len(scenes) * minimum_scene_duration:.2f}s."
            )

        remaining = expected_duration - normalized_total

        if remaining > 0.0001:
            # Distribute remaining time proportionally according
            # to the original LLM durations.
            weight_total = sum(source_durations)

            for index in range(len(normalized)):
                share = (
                    remaining
                    * source_durations[index]
                    / weight_total
                )

                normalized[index] += share

        # --------------------------------------------------------
        # Round durations while preserving exact total.
        # --------------------------------------------------------

        rounded = [
            round(duration, 2)
            for duration in normalized
        ]

        rounded_total = sum(rounded)
        rounding_difference = (
            expected_duration - rounded_total
        )

        # Apply the rounding remainder to the final scene.
        rounded[-1] = round(
            rounded[-1] + rounding_difference,
            2,
        )

        if rounded[-1] < minimum_scene_duration:
            raise ScenePlannerError(
                "Final scene duration became invalid during "
                "duration normalization."
            )

        # --------------------------------------------------------
        # Final duration validation
        # --------------------------------------------------------

        final_total = round(
            sum(rounded),
            2,
        )

        if abs(
            final_total - expected_duration
        ) > 0.01:
            raise ScenePlannerError(
                "Scenes could not be normalized to the requested "
                f"duration. Requested={expected_duration:.2f}s, "
                f"Actual={final_total:.2f}s."
            )

        # --------------------------------------------------------
        # Apply normalized durations and rebuild timestamps.
        # --------------------------------------------------------

        current_time = 0.0

        for index, (
            scene,
            duration,
        ) in enumerate(
            zip(scenes, rounded),
            start=1,
        ):
            start_time = round(
                current_time,
                2,
            )

            end_time = round(
                start_time + duration,
                2,
            )

            scene.scene_number = index
            scene.duration_seconds = duration
            scene.start_time_seconds = start_time
            scene.end_time_seconds = end_time

            current_time = end_time

        # --------------------------------------------------------
        # Final timestamp correction.
        # --------------------------------------------------------

        final_scene = scenes[-1]

        final_scene.end_time_seconds = round(
            expected_duration,
            2,
        )

        final_scene.duration_seconds = round(
            final_scene.end_time_seconds
            - final_scene.start_time_seconds,
            2,
        )

        # --------------------------------------------------------
        # Final consistency checks.
        # --------------------------------------------------------

        for scene in scenes:

            calculated_duration = round(
                scene.end_time_seconds
                - scene.start_time_seconds,
                2,
            )

            if abs(
                calculated_duration
                - scene.duration_seconds
            ) > 0.01:
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} has inconsistent "
                    "start/end/duration values."
                )

            if scene.end_time_seconds <= (
                scene.start_time_seconds
            ):
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} has an invalid "
                    "time range."
                )

        previous_end = 0.0

        for scene in scenes:

            if abs(
                scene.start_time_seconds
                - previous_end
            ) > 0.01:
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} is not sequential "
                    "with the previous scene."
                )

            previous_end = scene.end_time_seconds

        if abs(
            previous_end - expected_duration
        ) > 0.01:
            raise ScenePlannerError(
                "Final scene timeline does not cover the complete "
                f"requested duration. "
                f"Requested={expected_duration:.2f}s, "
                f"Actual={previous_end:.2f}s."
            )

    @staticmethod
    def _validate_plan(
        plan: ScenePlan,
        expected_duration: float,
    ) -> None:
        """
        Validate and normalize a generated ScenePlan.

        Important architecture rule:

            LLM -> scene content and approximate timing
            Application -> exact final timing

        This prevents small LLM arithmetic errors from breaking
        the generation pipeline.
        """

        if not isinstance(
            plan,
            ScenePlan,
        ):
            raise ScenePlannerError(
                "plan must be a ScenePlan."
            )

        try:
            expected_duration = float(
                expected_duration
            )
        except (
            TypeError,
            ValueError,
        ) as error:
            raise ScenePlannerError(
                "Expected video duration is invalid."
            ) from error

        if expected_duration <= 0:
            raise ScenePlannerError(
                "Expected video duration must be greater than zero."
            )

        scenes = plan.scenes

        if not scenes:
            raise ScenePlannerError(
                "Scene plan contains no scenes."
            )

        # --------------------------------------------------------
        # Validate scene numbering before normalization.
        # --------------------------------------------------------

        for index, scene in enumerate(
            scenes,
            start=1,
        ):
            scene.scene_number = index

        # --------------------------------------------------------
        # Normalize duration and timestamps.
        # --------------------------------------------------------

        ScenePlanner._normalize_scene_durations(
            scenes=scenes,
            expected_duration=expected_duration,
        )

        # --------------------------------------------------------
        # The plan's total duration must match the requested
        # duration exactly.
        # --------------------------------------------------------

        plan.total_duration_seconds = round(
            expected_duration,
            2,
        )

        actual_total = round(
            sum(
                float(scene.duration_seconds)
                for scene in scenes
            ),
            2,
        )

        if abs(
            actual_total - expected_duration
        ) > 0.01:
            raise ScenePlannerError(
                "Scene plan duration mismatch after normalization. "
                f"Requested={expected_duration:.2f}s, "
                f"Actual={actual_total:.2f}s."
            )

        # --------------------------------------------------------
        # Validate sequential scene coverage.
        # --------------------------------------------------------

        previous_end = 0.0

        for scene in scenes:

            if scene.start_time_seconds < 0:
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} has a negative "
                    "start time."
                )

            if scene.end_time_seconds <= (
                scene.start_time_seconds
            ):
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} has an invalid "
                    "end time."
                )

            if abs(
                scene.start_time_seconds
                - previous_end
            ) > 0.01:
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} does not start "
                    "where the previous scene ends."
                )

            calculated_duration = round(
                scene.end_time_seconds
                - scene.start_time_seconds,
                2,
            )

            if abs(
                calculated_duration
                - scene.duration_seconds
            ) > 0.01:
                raise ScenePlannerError(
                    f"Scene {scene.scene_number} duration does not "
                    "match its start/end timestamps."
                )

            previous_end = scene.end_time_seconds

        # --------------------------------------------------------
        # Complete timeline check.
        # --------------------------------------------------------

        if abs(
            previous_end - expected_duration
        ) > 0.01:
            raise ScenePlannerError(
                "Scenes do not cover the complete requested "
                f"video duration. Requested="
                f"{expected_duration:.2f}s, Actual="
                f"{previous_end:.2f}s."
            )