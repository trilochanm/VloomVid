"""Add admin role, account status, audit logs, deletion requests, and welcome bonus tombstones.

Revision ID: 3e8f1b2c4a5d
Revises: e819b5d1a49f
Create Date: 2026-10-24
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3e8f1b2c4a5d"
down_revision: Union[str, Sequence[str], None] = "e819b5d1a49f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Alter users table using batch mode for SQLite compatibility
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column(
                "role",
                sa.String(length=50),
                nullable=False,
                server_default="customer",
            )
        )
        batch_op.add_column(
            sa.Column(
                "account_status",
                sa.String(length=50),
                nullable=False,
                server_default="active",
            )
        )
        batch_op.add_column(
            sa.Column(
                "suspension_reason",
                sa.String(length=500),
                nullable=True,
            )
        )

    # 2. Evidence-based account status backfill
    users_table = sa.table(
        "users",
        sa.column("email", sa.String(length=320)),
        sa.column("password_hash", sa.String(length=255)),
        sa.column("is_active", sa.Boolean()),
        sa.column("account_status", sa.String(length=50)),
    )
    # Anonymized/deleted accounts with matching forensic signature become 'deleted'
    op.execute(
        users_table.update()
        .where(
            users_table.c.email.like("deleted_%@deleted.local"),
            users_table.c.password_hash.is_(None),
        )
        .values(account_status="deleted")
    )
    # Inactive non-deleted accounts (if any) become 'deactivated'
    op.execute(
        users_table.update()
        .where(
            users_table.c.is_active.is_(False),
            users_table.c.account_status != "deleted",
        )
        .values(account_status="deactivated")
    )

    # 3. Create admin_audit_logs table matching AdminAuditLogDB
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column("admin_user_id", sa.String(length=100), nullable=False),
        sa.Column("target_user_id", sa.String(length=100), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("outcome", sa.String(length=50), nullable=False, server_default="success"),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admin_audit_logs_admin_user_id", "admin_audit_logs", ["admin_user_id"])
    op.create_index("ix_admin_audit_logs_target_user_id", "admin_audit_logs", ["target_user_id"])
    op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"])
    op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"])

    # 4. Create account_deletion_requests table matching AccountDeletionRequestDB (no foreign key CASCADE)
    op.create_table(
        "account_deletion_requests",
        sa.Column("id", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(length=100), nullable=False),
        sa.Column("user_email_snapshot", sa.String(length=320), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("admin_notes", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by_admin_id", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_account_deletion_requests_user_id", "account_deletion_requests", ["user_id"])
    op.create_index("ix_account_deletion_requests_status", "account_deletion_requests", ["status"])

    # 5. Create welcome_bonus_tombstones table matching WelcomeBonusTombstoneDB
    op.create_table(
        "welcome_bonus_tombstones",
        sa.Column("id", sa.String(length=100), primary_key=True, nullable=False),
        sa.Column("identity_hmac", sa.String(length=64), nullable=False),
        sa.Column("identity_type", sa.String(length=20), nullable=False, server_default="email"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("identity_hmac", name="uq_welcome_bonus_tombstones_identity_hmac"),
    )
    op.create_index("ix_welcome_bonus_tombstones_identity_hmac", "welcome_bonus_tombstones", ["identity_hmac"])


def downgrade() -> None:
    # Drop welcome_bonus_tombstones
    op.drop_index("ix_welcome_bonus_tombstones_identity_hmac", table_name="welcome_bonus_tombstones")
    op.drop_table("welcome_bonus_tombstones")

    # Drop account_deletion_requests
    op.drop_index("ix_account_deletion_requests_status", table_name="account_deletion_requests")
    op.drop_index("ix_account_deletion_requests_user_id", table_name="account_deletion_requests")
    op.drop_table("account_deletion_requests")

    # Drop admin_audit_logs
    op.drop_index("ix_admin_audit_logs_created_at", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_action", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_target_user_id", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_logs_admin_user_id", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")

    # Revert users table alterations via batch mode
    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("suspension_reason")
        batch_op.drop_column("account_status")
        batch_op.drop_column("role")
