from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.repository import ModelPricingRepository


DEFAULT_TARGET_GROSS_MARGIN = Decimal("0.50")


@dataclass(frozen=True)
class _ManagedModelPricing:
    id: str
    provider: str
    model: str
    input_type: str
    output_type: str
    billing_unit: str
    billing_quantity: int
    price_usd_micros: int
    is_active: bool
    generation_mode: str
    currency: str
    effective_at: datetime
    source: str
    pricing_parameters: dict = field(default_factory=dict)


class PricingService:
    """
    Calculates provider cost and customer-equivalent value
    for AI generation usage.

    Provider pricing is stored in ModelPricingDB or ManagedVideoModelDB.
    Margin is applied here, not in the database.
    """

    def __init__(
        self,
        db: Session,
        target_gross_margin: Decimal | None = None,
    ):
        margin = (
            target_gross_margin
            if target_gross_margin is not None
            else getattr(settings, "TARGET_GROSS_MARGIN", DEFAULT_TARGET_GROSS_MARGIN)
        )
        if not isinstance(margin, Decimal):
            margin = Decimal(str(margin))

        if not 0 <= margin < 1:
            raise ValueError(
                "Target gross margin must be between 0 and 1."
            )

        self.db = db
        self.repository = ModelPricingRepository(db)
        self.target_gross_margin = margin

    # ---------------------------------------------------------
    # GET PRICING
    # ---------------------------------------------------------

    def get_pricing(
        self,
        provider: str,
        model: str,
        generation_mode: str | None = None,
    ):
        clean_provider = provider.strip().lower()
        clean_model = model.strip().lower()

        # 1. Check ManagedVideoModelDB for active managed model or intentional administrative disablement
        try:
            from backend.database.models import ManagedVideoModelDB

            stmt = select(ManagedVideoModelDB).where(
                func.lower(ManagedVideoModelDB.provider_id) == clean_provider,
                (
                    (func.lower(ManagedVideoModelDB.id) == clean_model)
                    | (func.lower(ManagedVideoModelDB.external_model_id) == clean_model)
                    | (func.lower(ManagedVideoModelDB.external_image_model_id) == clean_model)
                ),
            ).order_by(ManagedVideoModelDB.created_at.desc())

            managed_model = self.db.scalar(stmt)
            if managed_model is not None:
                # Intentional administrative disablement or archival must NOT be bypassed
                if not managed_model.is_enabled or managed_model.is_archived:
                    status = "archived" if managed_model.is_archived else "disabled"
                    raise ValueError(
                        f"Model '{provider}/{model}' is {status} by administrator."
                    )

                if generation_mode and managed_model.generation_modes:
                    if generation_mode not in managed_model.generation_modes:
                        raise ValueError(
                            f"Generation mode '{generation_mode}' is not supported by {provider}/{model}."
                        )

                base_price = managed_model.base_price_usd_micros
                if base_price is None or base_price <= 0:
                    raise ValueError(
                        f"Invalid or missing pricing for {provider}/{model}."
                    )

                rates = dict(managed_model.rates_by_resolution or {})
                if managed_model.rates_by_audio:
                    for k, v in managed_model.rates_by_audio.items():
                        rates[k] = v
                pricing_parameters = {"rates": rates} if rates else {}

                return _ManagedModelPricing(
                    id=f"managed-pricing-{managed_model.id}",
                    provider=managed_model.provider_id,
                    model=model,
                    input_type=(
                        managed_model.input_types[0]
                        if managed_model.input_types
                        else "text"
                    ),
                    output_type="video",
                    billing_unit=managed_model.price_unit or "second",
                    billing_quantity=managed_model.billing_quantity or 1,
                    price_usd_micros=base_price,
                    is_active=True,
                    generation_mode=generation_mode or (
                        managed_model.generation_modes[0]
                        if managed_model.generation_modes
                        else "text-to-video"
                    ),
                    currency="USD",
                    effective_at=managed_model.updated_at or managed_model.created_at,
                    source=f"Managed model registry ({managed_model.display_name})",
                    pricing_parameters=pricing_parameters,
                )
        except ValueError:
            raise
        except Exception:
            # If managed table is missing or unmigrated, safely fall back to baseline
            pass

        # 2. Baseline fallback repository
        pricing = self.repository.get_by_provider_model(
            provider=provider,
            model=model,
            generation_mode=generation_mode,
        )

        if pricing is None:
            # Check for alternative registered identifier in repository (e.g. endpoint ID vs model name)
            from backend.providers.registry import list_models
            for reg in list_models():
                if reg.provider.lower() == clean_provider:
                    aliases = [reg.name]
                    if reg.fal_model_id:
                        aliases.append(reg.fal_model_id)
                    if reg.fal_image_model_id:
                        aliases.append(reg.fal_image_model_id)
                    if clean_model in [a.lower() for a in aliases]:
                        for alias in aliases:
                            if alias.lower() != clean_model:
                                pricing = self.repository.get_by_provider_model(
                                    provider=provider,
                                    model=alias,
                                    generation_mode=generation_mode,
                                )
                                if pricing is not None:
                                    break
                    if pricing is not None:
                        break


        if pricing is None:
            raise ValueError(
                f"Active pricing not found for "
                f"{provider}/{model}"
            )

        if pricing.price_usd_micros is None or pricing.price_usd_micros <= 0:
            raise ValueError(
                f"Invalid or missing pricing for {provider}/{model}."
            )

        return pricing

    def estimate_request(
        self,
        *,
        provider: str,
        model: str,
        generation_mode: str,
        duration_seconds: int,
        resolution: str | None,
        aspect_ratio: str | None,
        generate_audio: bool | None,
    ) -> tuple[Decimal, Decimal, Decimal, object]:
        pricing = self.get_pricing(
            provider=provider,
            model=model,
            generation_mode=generation_mode,
        )
        usage_quantity = Decimal(duration_seconds)
        if pricing.billing_unit == "token":
            if not resolution or not aspect_ratio:
                raise ValueError(
                    "Token-priced models require explicit resolution and aspect ratio."
                )
            dimensions = self._seedance_dimensions(
                resolution,
                aspect_ratio,
            )
            usage_quantity = (
                Decimal(dimensions[0] * dimensions[1] * duration_seconds * 24)
                / Decimal(1024)
            )
        elif pricing.billing_unit in {"request", "video"}:
            usage_quantity = Decimal(1)

        provider_cost = self.calculate_provider_cost(
            provider,
            model,
            usage_quantity,
            generation_mode=generation_mode,
            pricing_parameters={
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
                "generate_audio": generate_audio,
            },
        )
        customer_value = (
            provider_cost
            / (Decimal("1") - self.target_gross_margin)
        ).quantize(Decimal("0.000001"))
        return usage_quantity, provider_cost, customer_value, pricing

    # ---------------------------------------------------------
    # PROVIDER COST
    # ---------------------------------------------------------

    def calculate_provider_cost(
        self,
        provider: str,
        model: str,
        usage_quantity: int | Decimal,
        *,
        generation_mode: str | None = None,
        pricing_parameters: dict | None = None,
    ) -> Decimal:
        """
        Calculate actual provider cost.

        Example:
            $0.05 per second
            usage = 5 seconds

            cost = $0.25
        """

        usage = Decimal(str(usage_quantity))

        if usage <= 0:
            raise ValueError(
                "Usage quantity must be greater than zero."
            )

        pricing = self.get_pricing(
            provider=provider,
            model=model,
            generation_mode=generation_mode,
        )

        billing_quantity = Decimal(
            str(pricing.billing_quantity)
        )

        rate_micros = self._resolve_rate_micros(
            pricing.price_usd_micros,
            pricing.pricing_parameters,
            pricing_parameters or {},
        )
        price = (
            Decimal(rate_micros)
            / Decimal("1000000")
        )

        provider_cost = (
            usage
            / billing_quantity
            * price
        )

        return provider_cost.quantize(
            Decimal("0.000001")
        )

    @staticmethod
    def _resolve_rate_micros(
        default_rate: int,
        stored_parameters: dict | str | None,
        requested_parameters: dict,
    ) -> int:
        parameters = stored_parameters or {}
        if isinstance(parameters, str):
            parameters = json.loads(parameters)
        rates = parameters.get("rates")
        if not rates:
            return default_rate

        resolution = requested_parameters.get("resolution")
        if resolution is None:
            raise ValueError(
                "Pricing requires an explicit supported resolution."
            )
        if resolution in rates:
            return int(rates[resolution])

        audio = requested_parameters.get("generate_audio")
        rate_key = f"{resolution}:audio:{str(bool(audio)).lower()}"
        rate = rates.get(rate_key)
        if rate is None:
            raise ValueError(
                "Pricing is unavailable for the requested resolution and audio settings."
            )
        return int(rate)

    def calculate_estimate(
        self,
        *,
        provider: str,
        model: str,
        generation_mode: str,
        duration_seconds: int,
        resolution: str,
        aspect_ratio: str,
        generate_audio: bool,
    ) -> tuple[Decimal, Decimal, Decimal]:
        usage_quantity, provider_cost, customer_value, _ = (
            self.estimate_request(
                provider=provider,
                model=model,
                generation_mode=generation_mode,
                duration_seconds=duration_seconds,
                resolution=resolution,
                aspect_ratio=aspect_ratio,
                generate_audio=generate_audio,
            )
        )
        return usage_quantity, provider_cost, customer_value

    @staticmethod
    def _seedance_dimensions(
        resolution: str,
        aspect_ratio: str,
    ) -> tuple[int, int]:
        dimensions = {
            "480p": {
                "21:9": (992, 432),
                "16:9": (864, 496),
                "4:3": (752, 560),
                "1:1": (640, 640),
                "3:4": (560, 752),
                "9:16": (496, 864),
            },
            "720p": {
                "21:9": (1470, 630),
                "16:9": (1280, 720),
                "4:3": (1112, 834),
                "1:1": (960, 960),
                "3:4": (834, 1112),
                "9:16": (720, 1280),
            },
        }
        try:
            return dimensions[resolution][aspect_ratio]
        except KeyError as error:
            raise ValueError(
                "Unsupported resolution or aspect ratio for token pricing."
            ) from error

    # ---------------------------------------------------------
    # CUSTOMER VALUE
    # ---------------------------------------------------------

    def calculate_customer_value(
        self,
        provider: str,
        model: str,
        usage_quantity: int | Decimal,
        *,
        generation_mode: str | None = None,
        pricing_parameters: dict | None = None,
    ) -> Decimal:
        """
        Calculate customer-equivalent value using
        the configured target gross margin.

        Formula:

            revenue =
                provider_cost
                / (1 - gross_margin)
        """

        provider_cost = self.calculate_provider_cost(
            provider=provider,
            model=model,
            usage_quantity=usage_quantity,
            generation_mode=generation_mode,
            pricing_parameters=pricing_parameters,
        )

        denominator = (
            Decimal("1")
            - self.target_gross_margin
        )

        customer_value = (
            provider_cost
            / denominator
        )

        return customer_value.quantize(
            Decimal("0.000001")
        )
