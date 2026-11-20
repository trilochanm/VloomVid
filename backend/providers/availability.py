import time
from dataclasses import dataclass
from typing import Dict


@dataclass
class ModelHealth:
    """
    Runtime health information for a video model.
    """

    failure_count: int = 0
    last_failure_time: float | None = None
    cooldown_until: float | None = None


class ModelAvailabilityManager:
    """
    Tracks runtime model health.

    Uses a simple circuit-breaker approach:

        healthy
           ↓
       failures
           ↓
      threshold
           ↓
      circuit OPEN
           ↓
       cooldown
           ↓
      circuit CLOSED
    """

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        cooldown_seconds: int = 60,
    ):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds

        self._health: Dict[
            str,
            ModelHealth,
        ] = {}

    # =================================
    # INTERNAL HEALTH OBJECT
    # =================================

    def _get_health(
        self,
        model_name: str,
    ) -> ModelHealth:
        """
        Get or create health information
        for a model.
        """

        if model_name not in self._health:
            self._health[model_name] = ModelHealth()

        return self._health[model_name]

    # =================================
    # AVAILABILITY
    # =================================

    def is_available(
        self,
        model_name: str,
    ) -> bool:
        """
        Return True if the model is currently
        available for routing.
        """

        health = self._get_health(model_name)

        # ---------------------------------
        # No cooldown
        # ---------------------------------

        if health.cooldown_until is None:
            return True

        # ---------------------------------
        # Cooldown expired
        # ---------------------------------

        if time.time() >= health.cooldown_until:

            health.cooldown_until = None
            health.failure_count = 0
            health.last_failure_time = None

            return True

        # ---------------------------------
        # Still in cooldown
        # ---------------------------------

        return False

    # =================================
    # RECORD FAILURE
    # =================================

    def record_failure(
        self,
        model_name: str,
    ) -> None:
        """
        Record a failed generation attempt.

        Once failure_threshold is reached,
        the model enters cooldown.
        """

        health = self._get_health(model_name)

        health.failure_count += 1
        health.last_failure_time = time.time()

        # ---------------------------------
        # OPEN CIRCUIT
        # ---------------------------------

        if (
            health.failure_count
            >= self.failure_threshold
        ):
            health.cooldown_until = (
                time.time()
                + self.cooldown_seconds
            )

    # =================================
    # RECORD SUCCESS
    # =================================

    def record_success(
        self,
        model_name: str,
    ) -> None:
        """
        Reset model health after a successful
        generation.
        """

        health = self._get_health(model_name)

        health.failure_count = 0
        health.last_failure_time = None
        health.cooldown_until = None

    # =================================
    # FAILURE COUNT
    # =================================

    def get_failure_count(
        self,
        model_name: str,
    ) -> int:
        """
        Return the current failure count.
        """

        health = self._get_health(model_name)

        return health.failure_count

    # =================================
    # RESET
    # =================================

    def reset(
        self,
        model_name: str,
    ) -> None:
        """
        Completely reset model health.
        """

        self._health[model_name] = ModelHealth()

    # =================================
    # STATUS
    # =================================

    def get_status(
        self,
        model_name: str,
    ) -> dict:
        """
        Return detailed model health status.
        """

        health = self._get_health(model_name)

        return {
            "model": model_name,
            "available": self.is_available(
                model_name
            ),
            "failure_count": health.failure_count,
            "cooldown_until": health.cooldown_until,
        }