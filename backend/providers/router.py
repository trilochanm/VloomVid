from backend.providers.model import VideoModel
from backend.config import settings
from backend.providers.registry import list_models
from backend.providers.cost import VideoCostEstimator
from backend.providers.availability import (
    ModelAvailabilityManager,
)


class VideoModelRouter:
    """
    Intelligent video model router.

    Routing considers:

    - Model capabilities
    - Duration
    - Customer budget
    - Quality
    - Speed
    - Resolution
    - Audio
    - Dialogue
    - Reference images
    - Task / business intent
    - Model availability
    - Runtime failures
    - Fallback models
    """

    def __init__(
        self,
        availability_manager: (
            ModelAvailabilityManager | None
        ) = None,
    ):
        """
        Initialize router.
        """

        self.cost_estimator = (
            VideoCostEstimator()
        )

        self.availability_manager = (
            availability_manager
            or ModelAvailabilityManager()
        )

    # =================================
    # MAIN MODEL SELECTION
    # =================================

    def select_model(
        self,
        *,
        duration_seconds: float,
        budget: float | None = None,
        requires_audio: bool = False,
        requires_dialogue: bool = False,
        requires_image_to_video: bool = False,
        requires_reference_images: bool = False,
        minimum_quality: float = 0.0,
        preferred_resolution: str | None = None,
        priority: str = "balanced",
        task_type: str | None = None,
        exclude_models: set[str] | None = None,
    ) -> VideoModel:
        """
        Select the best compatible and available
        video model.

        Hard requirements are applied first.

        Then:

        1. Cost is calculated.
        2. Budget is enforced.
        3. Dynamic weights are applied.
        4. Task preferences are applied.
        5. Best model is selected.
        """

        # ---------------------------------
        # VALIDATE DURATION
        # ---------------------------------

        if duration_seconds <= 0:
            raise ValueError(
                "Duration must be greater than zero."
            )

        # ---------------------------------
        # NORMALIZE EXCLUSIONS
        # ---------------------------------

        excluded = {
            name.strip().lower()
            for name in (exclude_models or set())
        }

        # ---------------------------------
        # LOAD ENABLED + AVAILABLE MODELS
        # ---------------------------------

        candidates = [
            model
            for model in list_models()
            if (
                model.enabled
                and (
                    model.provider.lower() != "fal"
                    or settings.FAL_KEY
                    or settings.VIDEO_PROVIDER.lower() == "mock"
                )
                and (
                    model.provider.lower() != "heygen"
                    or settings.HEYGEN_API_KEY
                    or settings.VIDEO_PROVIDER.lower() == "mock"
                )
                and model.name.lower()
                not in excluded
                and self.availability_manager.is_available(
                    model.name
                )
            )
        ]

        # ---------------------------------
        # CAPABILITY FILTER
        # ---------------------------------

        if requires_audio:

            candidates = [
                model
                for model in candidates
                if model.supports_audio
            ]

        if requires_dialogue:

            candidates = [
                model
                for model in candidates
                if model.supports_dialogue
            ]

        if requires_image_to_video:

            candidates = [
                model
                for model in candidates
                if model.supports_image_to_video
            ]

        if requires_reference_images:

            candidates = [
                model
                for model in candidates
                if model.supports_reference_images
            ]

        # ---------------------------------
        # QUALITY FILTER
        # ---------------------------------

        candidates = [
            model
            for model in candidates
            if model.quality_score >= minimum_quality
        ]

        # ---------------------------------
        # RESOLUTION FILTER
        # ---------------------------------

        if preferred_resolution:

            candidates = [
                model
                for model in candidates
                if self._supports_resolution(
                    model,
                    preferred_resolution,
                )
            ]

        # ---------------------------------
        # NO COMPATIBLE MODEL
        # ---------------------------------

        if not candidates:

            raise ValueError(
                "No video model satisfies the "
                "requested requirements."
            )

        # ---------------------------------
        # CALCULATE ACTUAL ESTIMATED COST
        # ---------------------------------

        model_costs = {
            model.name: self.cost_estimator.estimate(
                model,
                duration_seconds=duration_seconds,
                resolution=preferred_resolution,
            )
            for model in candidates
        }

        # ---------------------------------
        # BUDGET FILTER
        # ---------------------------------

        if budget is not None:

            candidates = [
                model
                for model in candidates
                if model_costs[model.name]
                <= budget
            ]

        # ---------------------------------
        # NO MODEL WITHIN BUDGET
        # ---------------------------------

        if not candidates:

            raise ValueError(
                "No compatible video model "
                "fits the requested budget."
            )

        # ---------------------------------
        # DYNAMIC WEIGHTS
        # ---------------------------------

        weights = self._get_weights(
            priority=priority,
            requires_audio=requires_audio,
            requires_dialogue=requires_dialogue,
        )

        # ---------------------------------
        # TASK PREFERENCES
        # ---------------------------------

        task_preferences = (
            self._get_task_preferences(
                task_type
            )
        )

        # ---------------------------------
        # COST RANGE
        # ---------------------------------

        costs = [
            model_costs[model.name]
            for model in candidates
        ]

        min_cost = min(costs)
        max_cost = max(costs)

        # ---------------------------------
        # MODEL SCORE
        # ---------------------------------

        def score(model: VideoModel) -> float:

            actual_cost = model_costs[
                model.name
            ]

            # -----------------------------
            # COST EFFICIENCY
            # -----------------------------

            if max_cost == min_cost:

                cost_efficiency = 10.0

            else:

                cost_efficiency = (
                    10.0
                    * (
                        max_cost
                        - actual_cost
                    )
                    / (
                        max_cost
                        - min_cost
                    )
                )

            # -----------------------------
            # AUDIO SCORE
            # -----------------------------

            audio_score = 0.0

            if (
                requires_audio
                or requires_dialogue
            ):
                audio_score = (
                    model.audio_score
                    * weights["audio"]
                )

            # -----------------------------
            # BASE SCORE
            # -----------------------------

            base_score = (
                model.quality_score
                * weights["quality"]

                + cost_efficiency
                * weights["cost"]

                + model.speed_score
                * weights["speed"]

                + model.resolution_score
                * weights["resolution"]

                + audio_score
            )

            # -----------------------------
            # TASK BONUS
            # -----------------------------

            task_bonus = (
                task_preferences.get(
                    model.name,
                    0.0,
                )
            )

            return base_score + task_bonus

        # ---------------------------------
        # SELECT BEST
        # ---------------------------------

        return max(
            candidates,
            key=score,
        )

    # =================================
    # FALLBACK SELECTION
    # =================================

    def select_fallback(
        self,
        *,
        failed_model: str,
        duration_seconds: float,
        budget: float | None = None,
        requires_audio: bool = False,
        requires_dialogue: bool = False,
        requires_image_to_video: bool = False,
        requires_reference_images: bool = False,
        minimum_quality: float = 0.0,
        preferred_resolution: str | None = None,
        priority: str = "balanced",
        task_type: str | None = None,
    ) -> VideoModel:
        """
        Record a failed model and select another
        compatible model.

        The failed model is excluded immediately
        for the current fallback decision.

        Repeated failures also contribute to the
        circuit breaker.
        """

        failed_model = (
            failed_model.strip().lower()
        )

        # ---------------------------------
        # RECORD FAILURE
        # ---------------------------------

        self.availability_manager.record_failure(
            failed_model
        )

        # ---------------------------------
        # EXCLUDE FAILED MODEL IMMEDIATELY
        # ---------------------------------

        return self.select_model(
            duration_seconds=duration_seconds,
            budget=budget,
            requires_audio=requires_audio,
            requires_dialogue=requires_dialogue,
            requires_image_to_video=(
                requires_image_to_video
            ),
            requires_reference_images=(
                requires_reference_images
            ),
            minimum_quality=minimum_quality,
            preferred_resolution=preferred_resolution,
            priority=priority,
            task_type=task_type,
            exclude_models={
                failed_model
            },
        )

    # =================================
    # SUCCESS
    # =================================

    def record_success(
        self,
        model_name: str,
    ) -> None:
        """
        Tell the availability manager that
        generation succeeded.
        """

        self.availability_manager.record_success(
            model_name
        )

    # =================================
    # FAILURE
    # =================================

    def record_failure(
        self,
        model_name: str,
    ) -> None:
        """
        Record a generation failure.
        """

        self.availability_manager.record_failure(
            model_name
        )

    # =================================
    # DYNAMIC WEIGHTS
    # =================================

    def _get_weights(
        self,
        *,
        priority: str,
        requires_audio: bool,
        requires_dialogue: bool,
    ) -> dict[str, float]:
        """
        Determine scoring weights.
        """

        priority = priority.strip().lower()

        # ---------------------------------
        # BALANCED
        # ---------------------------------

        weights = {
            "quality": 0.30,
            "cost": 0.20,
            "speed": 0.15,
            "resolution": 0.15,
            "audio": 0.20,
        }

        # ---------------------------------
        # BUDGET
        # ---------------------------------

        if priority == "budget":

            weights = {
                "quality": 0.20,
                "cost": 0.40,
                "speed": 0.25,
                "resolution": 0.10,
                "audio": 0.05,
            }

        # ---------------------------------
        # QUALITY
        # ---------------------------------

        elif priority == "quality":

            weights = {
                "quality": 0.45,
                "cost": 0.10,
                "speed": 0.10,
                "resolution": 0.25,
                "audio": 0.10,
            }

        # ---------------------------------
        # SPEED
        # ---------------------------------

        elif priority == "speed":

            weights = {
                "quality": 0.20,
                "cost": 0.25,
                "speed": 0.40,
                "resolution": 0.10,
                "audio": 0.05,
            }

        # ---------------------------------
        # AUDIO
        # ---------------------------------

        elif priority == "audio":

            weights = {
                "quality": 0.25,
                "cost": 0.10,
                "speed": 0.10,
                "resolution": 0.10,
                "audio": 0.45,
            }

        # ---------------------------------
        # AUTOMATIC AUDIO PRIORITY
        # ---------------------------------

        if (
            requires_audio
            or requires_dialogue
        ):

            weights = {
                "quality": 0.25,
                "cost": 0.10,
                "speed": 0.10,
                "resolution": 0.10,
                "audio": 0.45,
            }

        return weights

    # =================================
    # TASK PREFERENCES
    # =================================

    def _get_task_preferences(
        self,
        task_type: str | None,
    ) -> dict[str, float]:
        """
        Return task-specific model preferences.

        These are soft preferences.

        They do NOT override:

        - Capability requirements
        - Budget
        - Resolution
        - Availability
        """

        if not task_type:
            return {}

        task_type = task_type.strip().lower()

        preferences = {

            # -----------------------------
            # Budget social
            # -----------------------------

            "budget_social": {
                "wan": 2.0,
                "ovi": 1.0,
            },

            # -----------------------------
            # Product advertisement
            # -----------------------------

            "product_ad": {
                "wan": 4.0,
                "kling": 4.5,
            },

            # -----------------------------
            # Cinematic advertisement
            # -----------------------------

            "cinematic_ad": {
                "kling": 4.5,
                "veo": 5.0,
            },

            # -----------------------------
            # Talking character
            # -----------------------------

            "talking_character": {
                "ovi": 4.0,
                "veo": 2.0,
            },

            # -----------------------------
            # Reference-heavy story
            # -----------------------------

            "reference_story": {
                "seedance": 4.0,
                "kling": 2.0,
            },

            # -----------------------------
            # Premium 4K
            # -----------------------------

            "premium_4k": {
                "veo": 5.0,
                "seedance": 4.0,
            },
        }

        return preferences.get(
            task_type,
            {},
        )

    # =================================
    # RESOLUTION SUPPORT
    # =================================

    @staticmethod
    def _supports_resolution(
        model: VideoModel,
        requested: str,
    ) -> bool:
        """
        Check whether a model can satisfy
        the requested resolution.
        """

        if model.supported_resolutions:
            return requested in model.supported_resolutions

        if not model.max_resolution:
            return False

        resolution_rank = {
            "720p": 1,
            "1080p": 2,
            "1440p": 3,
            "4k": 4,
        }

        requested_rank = resolution_rank.get(
            requested.lower()
        )

        model_rank = resolution_rank.get(
            model.max_resolution.lower()
        )

        if (
            requested_rank is None
            or model_rank is None
        ):
            return False

        return model_rank >= requested_rank