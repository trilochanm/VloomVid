from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import DateTime
from sqlalchemy import JSON
from sqlalchemy import Numeric
from sqlalchemy import String
from sqlalchemy import Text
from sqlalchemy import Integer

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from backend.database.connection import Base



def utc_now() -> datetime:
    """Return the current UTC datetime."""
    return datetime.now(timezone.utc)


class VideoJobDB(Base):
    """
    Persistent database model for video-generation jobs.
    """

    __tablename__ = "video_jobs"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="queued",
    )

    duration_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    image_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    output_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_settings: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    estimated_cost_usd_micros: Mapped[int | None] = mapped_column(
        nullable=True,
    )

    actual_cost_usd_micros: Mapped[int | None] = mapped_column(
        nullable=True,
    )

    cost_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unavailable",
    )

    provider_request_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    provider_usage_quantity: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 6),
        nullable=True,
    )

    provider_usage_unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    latency_ms: Mapped[int | None] = mapped_column(
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class UserDB(Base):
    """
    Persistent database model for SaaS users.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    email: Mapped[str] = mapped_column(
        String(320),
        nullable=False,
        unique=True,
        index=True,
    )

    password_hash: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="customer",
    )

    account_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="active",
    )

    auth_token_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    suspension_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class PasswordResetTokenDB(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_password_reset_tokens_token_hash"),
        Index("ix_password_reset_tokens_user_id", "user_id"),
        Index("ix_password_reset_tokens_expires_at", "expires_at"),
        Index(
            "uq_password_reset_tokens_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("consumed_at IS NULL AND revoked_at IS NULL"),
            postgresql_where=text("consumed_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class PasswordResetRateLimitDB(Base):
    __tablename__ = "password_reset_rate_limits"
    __table_args__ = (
        Index(
            "ix_password_reset_rate_limits_window_started_at",
            "window_started_at",
        ),
    )

    key_hash: Mapped[str] = mapped_column(
        String(64),
        primary_key=True,
    )

    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )


class UserOAuthAccountDB(Base):
    """
    Linked OAuth identity for an external provider (e.g. google, apple).
    """

    __tablename__ = "user_oauth_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_user_id", name="uq_user_oauth_provider_user_id"),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    provider_user_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class PlanDB(Base):
    """
    Persistent database model for SaaS subscription plans.
    """

    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
    )

    monthly_credits: Mapped[int] = mapped_column(
        nullable=False,
    )

    price_cents: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class PlanPriceDB(Base):
    """
    Versioned pricing and monthly credit release for a plan interval.
    """

    __tablename__ = "plan_prices"
    __table_args__ = (
        CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_plan_prices_billing_interval",
        ),
        CheckConstraint(
            "amount_cents > 0",
            name="ck_plan_prices_positive_amount",
        ),
        CheckConstraint(
            "monthly_credit_release >= 0",
            name="ck_plan_prices_nonnegative_credit_release",
        ),
        CheckConstraint(
            "length(currency) = 3",
            name="ck_plan_prices_currency_length",
        ),
        CheckConstraint(
            "version > 0",
            name="ck_plan_prices_positive_version",
        ),
        UniqueConstraint(
            "plan_id",
            "billing_interval",
            "version",
            name="uq_plan_prices_plan_interval_version",
        ),
        Index(
            "uq_plan_prices_active_interval",
            "plan_id",
            "billing_interval",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active = true"),
        ),
        Index("ix_plan_prices_plan_id", "plan_id"),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    plan_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("plans.id", ondelete="RESTRICT"),
        nullable=False,
    )

    billing_interval: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    amount_cents: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
    )

    monthly_credit_release: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class ModelPricingDB(Base):
    """
    Stores provider/model pricing used by the
    SaaS usage and credit system.
    """

    __tablename__ = "model_pricing"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True,
    )

    input_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    output_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    billing_unit: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    billing_quantity: Mapped[int] = mapped_column(
        nullable=False,
        default=1,
    )

    generation_mode: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="text-to-video",
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
    )

    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    source: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="Existing configured pricing",
    )

    pricing_parameters: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    price_usd_micros: Mapped[int] = mapped_column(
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class UserCreditAccountDB(Base):
    """
    Stores the current credit balance for a user.

    Credits are stored as integer microcredits to avoid
    floating-point precision problems.

    1 credit = 100 microcredits.
    """

    __tablename__ = "user_credit_accounts"

    user_id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    balance_microcredits: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class CreditLedgerEntryDB(Base):
    """
    Immutable record of every credit movement.

    Positive amount  = credit added
    Negative amount  = credit consumed
    """

    __tablename__ = "credit_ledger"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    amount_microcredits: Mapped[int] = mapped_column(
        nullable=False,
    )

    entry_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    reference_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class UserSubscriptionDB(Base):
    """
    Stores a user's current subscription.
    """

    __tablename__ = "user_subscriptions"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    plan_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="active",
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    current_period_end: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class AdminAuditLogDB(Base):
    """
    Immutable audit record for administrative actions.
    """

    __tablename__ = "admin_audit_logs"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    admin_user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    target_user_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )

    action: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    reason: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    outcome: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="success",
    )

    details: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )


class AccountDeletionRequestDB(Base):
    """
    Tracks customer-initiated account deletion requests for administrative review.
    Preserves audit history independently of user row lifecycle (retention-safe: no CASCADE deletion).
    """

    __tablename__ = "account_deletion_requests"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    user_email_snapshot: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
        index=True,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    admin_notes: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    reviewed_by_admin_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class WelcomeBonusTombstoneDB(Base):
    """
    Cryptographically fingerprinted records of identities that have already claimed welcome credits.
    Prevents repeat welcome-credit harvesting after account deletion while preserving privacy.
    """

    __tablename__ = "welcome_bonus_tombstones"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    identity_hmac: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )

    identity_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="email",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class ManagedVideoModelDB(Base):
    """
    Administrator-managed video-generation model configuration.

    Precedence and Fallback Rules:
    1. If a model exists in ManagedVideoModelDB (by internal ID or external model ID),
       the database configuration is the SOLE authority.
    2. If is_enabled=False or is_archived=True, the model is disabled or archived
       and MUST NOT be resurrected by in-memory fallbacks.
    3. If ManagedVideoModelDB has no record for a model, the baseline in-memory
       registry (VIDEO_MODELS / VIDEO_OPTIONS) serves as a fallback.
    """

    __tablename__ = "managed_video_models"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    provider_id: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    external_model_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )

    external_image_model_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    display_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_modes: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    input_types: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    supported_durations: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    supported_resolutions: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    supported_aspect_ratios: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    supports_audio: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    supports_dialogue: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    supports_reference_images: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    adapter_config: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    pricing_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="per_second",
    )

    price_unit: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="second",
    )

    billing_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    base_price_usd_micros: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    rates_by_resolution: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    rates_by_audio: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    promotional_price_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    promo_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        index=True,
    )

    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
    )

    validation_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="unverified",
    )

    validation_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    last_validated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    replaced_by_model_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )


class PaymentOrderDB(Base):
    """
    Persistent record of a payment-gateway checkout order (e.g. Razorpay).

    Amount and currency are resolved authoritatively on the server from
    ``plan_prices`` and never trusted from client payloads.
    """

    __tablename__ = "payment_orders"
    __table_args__ = (
        CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_payment_orders_billing_interval",
        ),
        CheckConstraint(
            "amount_cents > 0",
            name="ck_payment_orders_positive_amount",
        ),
        CheckConstraint(
            "status IN ('created', 'paid', 'failed', 'refunded')",
            name="ck_payment_orders_status",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    plan_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("plans.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    plan_price_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("plan_prices.id", ondelete="RESTRICT"),
        nullable=False,
    )

    billing_interval: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="razorpay",
    )

    provider_order_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        unique=True,
        index=True,
    )

    provider_payment_id: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
        unique=True,
    )

    provider_signature: Mapped[str | None] = mapped_column(
        String(256),
        nullable=True,
    )

    amount_cents: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        default="USD",
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="created",
        index=True,
    )

    subscription_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class PaymentWebhookEventDB(Base):
    """
    Idempotency and audit log for verified payment-gateway webhook deliveries.
    """

    __tablename__ = "payment_webhook_events"

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    provider: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="razorpay",
    )

    event_id: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        unique=True,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    provider_order_id: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
        index=True,
    )

    provider_payment_id: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="processed",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class ImageJobDB(Base):
    """
    Persistent database model for AI image-generation jobs.
    """

    __tablename__ = "image_jobs"
    __table_args__ = (
        Index("ix_image_jobs_user_created", "user_id", "created_at"),
        Index("ix_image_jobs_user_idempotency", "user_id", "idempotency_key"),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    negative_prompt: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="queued",
    )

    aspect_ratio: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="1:1",
    )

    quality_tier: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="standard",
    )

    num_images: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    width: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    height: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    output_paths: Mapped[list] = mapped_column(
        JSON,
        nullable=False,
        default=list,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_settings: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    estimated_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    actual_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    charged_credits_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    provider_request_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    latency_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class AudioJobDB(Base):
    """
    Persistent database model for AI audio and music generation jobs.
    """

    __tablename__ = "audio_jobs"
    __table_args__ = (
        Index("ix_audio_jobs_user_created", "user_id", "created_at"),
        Index("ix_audio_jobs_user_idempotency", "user_id", "idempotency_key"),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    category: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="music",
    )

    prompt: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    lyrics: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="queued",
    )

    duration_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=30,
    )

    output_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_settings: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    estimated_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    actual_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    charged_credits_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    provider_request_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    latency_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class AvatarJobDB(Base):
    """
    Persistent database model for talking AI Avatar video jobs.
    """

    __tablename__ = "avatar_jobs"
    __table_args__ = (
        Index("ix_avatar_jobs_user_created", "user_id", "created_at"),
        Index("ix_avatar_jobs_user_idempotency", "user_id", "idempotency_key"),
    )

    id: Mapped[str] = mapped_column(
        String(100),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    model: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="queued",
    )

    input_mode: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="script",
    )

    script: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    resolution: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    duration_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
    )

    image_path: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    audio_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    output_path: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    generation_settings: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )

    estimated_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    actual_cost_usd_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    charged_credits_micros: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    provider_request_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    latency_ms: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
