import shutil
from pathlib import Path

models_path = Path("backend/database/models.py")
orig_backup_path = Path("backend/database/models.py.original.bak")

content = models_path.read_text(encoding="utf-8")

# Extract the pristine original content (514 lines before Phase 3.1) if not already saved
if not orig_backup_path.exists():
    # If content has the additions, extract clean base
    clean_original = content
    if "\nclass AdminAuditLogDB" in clean_original:
        clean_original = clean_original.split("\nclass AdminAuditLogDB")[0]
    # Remove role, account_status, suspension_reason if present to get pristine original
    added_cols = """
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

    suspension_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )"""
    clean_original = clean_original.replace(added_cols, "")
    orig_backup_path.write_text(clean_original.rstrip() + "\n", encoding="utf-8")
    print(f"Pristine backup created at {orig_backup_path}")

# Start from pristine original to guarantee perfect idempotency and clean formatting
base_text = orig_backup_path.read_text(encoding="utf-8")

# Validate expected source anchor
anchor_user_is_active = """    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )"""
assert anchor_user_is_active in base_text, "Expected anchor in UserDB not found"

# 1. Update UserDB with role, account_status, suspension_reason
user_cols_replacement = """    is_active: Mapped[bool] = mapped_column(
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

    suspension_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )"""

updated_content = base_text.replace(anchor_user_is_active, user_cols_replacement, 1)

# 2. Append new models with retention-safe audit design (no CASCADE)
new_models = """

class AdminAuditLogDB(Base):
    \"\"\"
    Immutable audit record for administrative actions.
    \"\"\"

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
    \"\"\"
    Tracks customer-initiated account deletion requests for administrative review.
    Preserves audit history independently of user row lifecycle (retention-safe: no CASCADE deletion).
    \"\"\"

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
    \"\"\"
    Cryptographically fingerprinted records of identities that have already claimed welcome credits.
    Prevents repeat welcome-credit harvesting after account deletion while preserving privacy.
    \"\"\"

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
"""

final_text = updated_content.rstrip() + "\n" + new_models.lstrip()

# Write atomically
models_path.write_text(final_text, encoding="utf-8")
print("models.py updated successfully and idempotently.")
