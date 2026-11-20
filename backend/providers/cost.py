from backend.providers.model import VideoModel


class VideoCostEstimator:
    """
    Estimates the cost of generating a video
    using a registered model.
    """

    def estimate(
        self,
        model: VideoModel,
        *,
        duration_seconds: float,
        resolution: str | None = None,
    ) -> float:
        """
        Estimate generation cost.

        Args:
            model: Video model metadata.
            duration_seconds: Requested video duration.

        Returns:
            Estimated cost in USD.
        """

        if duration_seconds <= 0:
            raise ValueError(
                "Duration must be greater than zero."
            )

        if model.price_unit == "second":
            resolution_rates = dict(model.price_per_unit_by_resolution)
            price_per_unit = model.price_per_unit
            if resolution_rates:
                selected_resolution = resolution
                if selected_resolution is None:
                    selected_resolution = max(
                        resolution_rates,
                        key=resolution_rates.__getitem__,
                    )
                if selected_resolution not in resolution_rates:
                    raise ValueError(
                        f"Unsupported resolution for {model.name}: "
                        f"{selected_resolution}"
                    )
                price_per_unit = resolution_rates[selected_resolution]

            return (
                price_per_unit * duration_seconds
            )

        if model.price_unit == "video":

            return model.price_per_unit

        raise ValueError(
            f"Unsupported price unit: "
            f"{model.price_unit}"
        )