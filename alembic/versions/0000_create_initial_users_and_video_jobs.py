"""Create initial foundational users and video_jobs tables.

Revision ID: 0000_create_initial_users_and_video_jobs
Revises:
Create Date: 2026-11-21
"""

from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0000_create_initial_users_and_video_jobs"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


EXPECTED_BASELINE_TABLES = {"users", "video_jobs"}

# Baseline column contracts: column_name -> (type_family, nullable)
# Reflects the exact foundational schema assumed by d6a56fea1445 before any
# later migration added user_id, duration_seconds, image_path, generation
# settings, role, account_status, auth_token_version, or nullable password_hash.
EXPECTED_USERS_COLUMNS = {
    "id": ("string", False),
    "email": ("string", False),
    "password_hash": ("string", False),
    "is_active": ("boolean", False),
    "created_at": ("datetime", False),
    "updated_at": ("datetime", False),
}

EXPECTED_VIDEO_JOBS_COLUMNS = {
    "id": ("string", False),
    "prompt": ("text", False),
    "provider": ("string", False),
    "model": ("string", False),
    "status": ("string", False),
    "output_path": ("text", True),
    "error": ("text", True),
    "created_at": ("datetime", False),
    "started_at": ("datetime", True),
    "completed_at": ("datetime", True),
}


def _classify_type_family(col_type: sa.types.TypeEngine) -> str:
    if isinstance(col_type, sa.Boolean):
        return "boolean"
    if isinstance(col_type, sa.DateTime):
        return "datetime"
    if isinstance(col_type, sa.Text):
        return "text"
    if isinstance(col_type, sa.String):
        return "string"
    if isinstance(col_type, sa.Integer):
        return "integer"
    if isinstance(col_type, sa.Numeric):
        return "numeric"
    if isinstance(col_type, sa.JSON):
        return "json"
    return type(col_type).__name__.lower()


def _is_compatible_type(expected_family: str, actual_type: sa.types.TypeEngine) -> bool:
    actual_family = _classify_type_family(actual_type)
    if expected_family == "string":
        return actual_family == "string"
    if expected_family == "text":
        return actual_family == "text"
    if expected_family == "boolean":
        return actual_family == "boolean"
    if expected_family == "datetime":
        return actual_family == "datetime"
    return actual_family == expected_family


def _validate_table(
    inspector: sa.Inspector,
    table_name: str,
    expected_columns: dict[str, tuple[str, bool]],
    *,
    require_unique_email: bool = False,
) -> None:
    columns = inspector.get_columns(table_name)
    actual_by_name = {col["name"]: col for col in columns}

    expected_names = set(expected_columns.keys())
    actual_names = set(actual_by_name.keys())

    missing = sorted(expected_names - actual_names)
    unexpected = sorted(actual_names - expected_names)
    if missing:
        raise RuntimeError(
            f"Baseline validation failed for '{table_name}': missing required "
            f"column(s): {missing}."
        )
    if unexpected:
        raise RuntimeError(
            f"Baseline validation failed for '{table_name}': unexpected or "
            f"later-revision column(s) present: {unexpected}. Untracked or "
            "modern databases require an explicit adoption procedure and "
            "cannot be adopted automatically by baseline migration 0000."
        )

    for col_name, (expected_family, expected_nullable) in expected_columns.items():
        actual_col = actual_by_name[col_name]
        actual_nullable = bool(actual_col.get("nullable", True))
        if actual_nullable != expected_nullable:
            raise RuntimeError(
                f"Baseline validation failed for '{table_name}.{col_name}': "
                f"expected nullable={expected_nullable}, found nullable={actual_nullable}."
            )
        actual_type = actual_col["type"]
        if not _is_compatible_type(expected_family, actual_type):
            raise RuntimeError(
                f"Baseline validation failed for '{table_name}.{col_name}': "
                f"expected type family '{expected_family}', found "
                f"'{actual_type}' ({_classify_type_family(actual_type)})."
            )

    pk = inspector.get_pk_constraint(table_name) or {}
    pk_cols = list(pk.get("constrained_columns") or [])
    if pk_cols != ["id"]:
        raise RuntimeError(
            f"Baseline validation failed for '{table_name}': expected primary "
            f"key ['id'], found {pk_cols}."
        )

    fks = inspector.get_foreign_keys(table_name) or []
    if fks:
        raise RuntimeError(
            f"Baseline validation failed for '{table_name}': expected no "
            f"foreign keys in baseline schema, found {len(fks)}."
        )

    if require_unique_email:
        has_unique_email = False
        for uq in inspector.get_unique_constraints(table_name) or []:
            if list(uq.get("column_names") or []) == ["email"]:
                has_unique_email = True
                break
        if not has_unique_email:
            for idx in inspector.get_indexes(table_name) or []:
                if idx.get("unique") and list(idx.get("column_names") or []) == ["email"]:
                    has_unique_email = True
                    break
        if not has_unique_email and inspector.bind.dialect.name == "sqlite":
            # SQLite inline column-level UNIQUE creates an autoindex (origin='u')
            # that SQLAlchemy's get_indexes()/get_unique_constraints() may omit.
            for row in inspector.bind.execute(
                sa.text(f'PRAGMA index_list("{table_name}")')
            ).mappings():
                if row["unique"]:
                    idx_name = row["name"]
                    idx_cols = [
                        col_row["name"]
                        for col_row in inspector.bind.execute(
                            sa.text(f'PRAGMA index_info("{idx_name}")')
                        ).mappings()
                    ]
                    if idx_cols == ["email"]:
                        has_unique_email = True
                        break
        if not has_unique_email:
            raise RuntimeError(
                "Baseline validation failed for 'users': missing required "
                "unique constraint or unique index on 'email'."
            )


def _create_baseline_tables() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "video_jobs",
        sa.Column("id", sa.String(length=100), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            nullable=False,
            server_default="queued",
        ),
        sa.Column("output_path", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def upgrade() -> None:
    """Create or strictly validate foundational users and video_jobs tables."""
    if context.is_offline_mode():
        _create_baseline_tables()
        return

    inspector = sa.inspect(op.get_bind())
    app_tables = set(inspector.get_table_names()) - {"alembic_version"}

    if not app_tables:
        _create_baseline_tables()
        return

    if app_tables == {"users"}:
        raise RuntimeError(
            "Partial baseline schema detected: 'users' exists but "
            "'video_jobs' is missing. Refusing to continue."
        )
    if app_tables == {"video_jobs"}:
        raise RuntimeError(
            "Partial baseline schema detected: 'video_jobs' exists but "
            "'users' is missing. Refusing to continue."
        )

    unexpected_tables = sorted(app_tables - EXPECTED_BASELINE_TABLES)
    if unexpected_tables or app_tables != EXPECTED_BASELINE_TABLES:
        raise RuntimeError(
            "Unexpected pre-existing application tables detected: "
            f"{sorted(app_tables)}. Untracked or modern init_db() databases "
            "require an explicit adoption procedure and cannot be adopted "
            "automatically by baseline migration 0000."
        )

    _validate_table(
        inspector,
        "users",
        EXPECTED_USERS_COLUMNS,
        require_unique_email=True,
    )
    _validate_table(
        inspector,
        "video_jobs",
        EXPECTED_VIDEO_JOBS_COLUMNS,
    )


def downgrade() -> None:
    """Drop foundational video_jobs and users tables (empty/fresh DB only)."""
    if context.is_offline_mode():
        op.drop_table("video_jobs")
        op.drop_index("ix_users_email", table_name="users")
        op.drop_table("users")
        return

    connection = op.get_bind()
    inspector = sa.inspect(connection)
    existing_tables = set(inspector.get_table_names())

    # Perform all non-empty safety checks BEFORE dropping any table
    populated: list[str] = []
    if "users" in existing_tables:
        users_tbl = sa.table("users", sa.column("id", sa.String(length=100)))
        user_count = connection.execute(
            sa.select(sa.func.count()).select_from(users_tbl)
        ).scalar_one()
        if user_count > 0:
            populated.append(f"users ({user_count} row(s))")

    if "video_jobs" in existing_tables:
        jobs_tbl = sa.table("video_jobs", sa.column("id", sa.String(length=100)))
        job_count = connection.execute(
            sa.select(sa.func.count()).select_from(jobs_tbl)
        ).scalar_one()
        if job_count > 0:
            populated.append(f"video_jobs ({job_count} row(s))")

    if populated:
        raise RuntimeError(
            "Refusing to downgrade baseline revision "
            "0000_create_initial_users_and_video_jobs: non-empty table(s) would "
            f"be destroyed: {', '.join(populated)}."
        )

    if "video_jobs" in existing_tables:
        op.drop_table("video_jobs")

    if "users" in existing_tables:
        user_indexes = {
            idx["name"] for idx in (inspector.get_indexes("users") or [])
        }
        if "ix_users_email" in user_indexes:
            op.drop_index("ix_users_email", table_name="users")
        op.drop_table("users")
