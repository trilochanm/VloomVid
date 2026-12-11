"""add user ownership to video jobs"""

import os
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d6a56fea1445"
down_revision: Union[str, Sequence[str], None] = "0000_create_initial_users_and_video_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _validate_existing_user_id_column(col_info: dict) -> bool:
    """Validate pre-existing video_jobs.user_id matches VARCHAR(100). Returns nullable flag."""
    col_type = col_info["type"]
    is_varchar = isinstance(col_type, sa.String) and not isinstance(col_type, sa.Text)
    col_length = getattr(col_type, "length", None)
    if not is_varchar or col_length != 100:
        raise RuntimeError(
            "Incompatible pre-existing column 'video_jobs.user_id': "
            f"expected VARCHAR(100), found {col_type!r} (length={col_length!r})."
        )
    return bool(col_info.get("nullable", True))


def _validate_existing_ownership_index(inspector: sa.Inspector, *, has_user_id: bool) -> bool:
    """Return True if a valid non-unique unconditional ix_video_jobs_user_id exists."""
    for idx in inspector.get_indexes("video_jobs") or []:
        if idx.get("name") != "ix_video_jobs_user_id":
            continue
        if not has_user_id:
            raise RuntimeError(
                "Incompatible pre-existing index 'ix_video_jobs_user_id' on "
                "'video_jobs': index exists without a 'user_id' column."
            )
        col_names = list(idx.get("column_names") or [])
        is_unique = bool(idx.get("unique", False))
        dialect_opts = idx.get("dialect_options") or {}
        has_where = bool(
            dialect_opts.get("sqlite_where") is not None
            or dialect_opts.get("postgresql_where") is not None
        )
        if col_names != ["user_id"] or is_unique or has_where:
            raise RuntimeError(
                "Incompatible pre-existing index 'ix_video_jobs_user_id' on 'video_jobs': "
                f"expected non-unique unconditional index on ['user_id'], found "
                f"columns={col_names}, unique={is_unique}, dialect_options={dialect_opts}."
            )
        return True
    return False


def upgrade() -> None:
    """
    Add user ownership to existing video jobs.
    """
    if context.is_offline_mode():
        raise RuntimeError(
            "Revision d6a56fea1445 requires online execution to inspect "
            "video_jobs and resolve LEGACY_USER_EMAIL ownership safely; "
            "offline --sql mode is not supported."
        )

    connection = op.get_bind()
    inspector = sa.inspect(connection)
    existing_tables = set(inspector.get_table_names())
    missing_tables = sorted({"users", "video_jobs"} - existing_tables)
    if missing_tables:
        raise RuntimeError(
            "Cannot add user ownership to video_jobs: required table(s) "
            f"missing: {missing_tables}."
        )

    # ---------------------------------------------
    # 1. Pre-DDL validation of existing column, index, and data
    # ---------------------------------------------
    cols_by_name = {col["name"]: col for col in inspector.get_columns("video_jobs")}
    has_user_id = "user_id" in cols_by_name
    existing_user_id_nullable = True
    if has_user_id:
        existing_user_id_nullable = _validate_existing_user_id_column(cols_by_name["user_id"])

    has_valid_index = _validate_existing_ownership_index(inspector, has_user_id=has_user_id)

    users_tbl = sa.table(
        "users",
        sa.column("id", sa.String(length=100)),
        sa.column("email", sa.String(length=320)),
    )

    if has_user_id:
        jobs_tbl = sa.table("video_jobs", sa.column("user_id", sa.String(length=100)))
        orphan_count = connection.execute(
            sa.select(sa.func.count())
            .select_from(jobs_tbl)
            .where(jobs_tbl.c.user_id.is_(None))
        ).scalar_one()

        if not existing_user_id_nullable and orphan_count > 0:
            raise RuntimeError(
                "Corrupted pre-existing schema: video_jobs.user_id is NOT NULL "
                f"but contains {orphan_count} row(s) with NULL user_id."
            )

        # Verify any existing non-NULL user_id values reference valid users
        invalid_owner_count = connection.execute(
            sa.select(sa.func.count())
            .select_from(jobs_tbl)
            .where(
                jobs_tbl.c.user_id.is_not(None),
                ~jobs_tbl.c.user_id.in_(sa.select(users_tbl.c.id)),
            )
        ).scalar_one()
        if invalid_owner_count > 0:
            raise RuntimeError(
                f"Cannot apply revision d6a56fea1445: {invalid_owner_count} "
                "existing video_jobs row(s) reference a user_id not present in users."
            )
    else:
        jobs_id_tbl = sa.table("video_jobs", sa.column("id", sa.String(length=100)))
        orphan_count = connection.execute(
            sa.select(sa.func.count()).select_from(jobs_id_tbl)
        ).scalar_one()

    # ---------------------------------------------
    # 2. Resolve configured LEGACY_USER_EMAIL only when orphaned rows exist
    # ---------------------------------------------
    owner_user_id: str | None = None
    if orphan_count > 0:
        legacy_email = (os.environ.get("LEGACY_USER_EMAIL") or "").strip()
        if not legacy_email:
            raise RuntimeError(
                f"Cannot backfill ownership for {orphan_count} orphaned "
                "video_jobs row(s): LEGACY_USER_EMAIL environment variable is not set."
            )

        owner_user_id = connection.execute(
            sa.select(users_tbl.c.id).where(users_tbl.c.email == legacy_email)
        ).scalar_one_or_none()
        if owner_user_id is None:
            raise RuntimeError(
                "Configured LEGACY_USER_EMAIL was not found in users table: "
                f"{legacy_email}"
            )

    # ---------------------------------------------
    # 3. Add nullable user_id column if absent
    # ---------------------------------------------
    if not has_user_id:
        with op.batch_alter_table("video_jobs", schema=None) as batch_op:
            batch_op.add_column(
                sa.Column(
                    "user_id",
                    sa.String(length=100),
                    nullable=True,
                )
            )

    # ---------------------------------------------
    # 4. Backfill ONLY orphaned rows (preserve existing non-NULL user_id values)
    # ---------------------------------------------
    if owner_user_id is not None:
        jobs_update_tbl = sa.table(
            "video_jobs",
            sa.column("user_id", sa.String(length=100)),
        )
        connection.execute(
            jobs_update_tbl.update()
            .where(jobs_update_tbl.c.user_id.is_(None))
            .values(user_id=owner_user_id)
        )

    # ---------------------------------------------
    # 5. Enforce NOT NULL and create ownership index if needed
    # ---------------------------------------------
    needs_not_null = (not has_user_id) or existing_user_id_nullable
    if needs_not_null or not has_valid_index:
        with op.batch_alter_table("video_jobs", schema=None) as batch_op:
            if needs_not_null:
                batch_op.alter_column(
                    "user_id",
                    existing_type=sa.String(length=100),
                    nullable=False,
                )
            if not has_valid_index:
                batch_op.create_index(
                    "ix_video_jobs_user_id",
                    ["user_id"],
                    unique=False,
                )


def downgrade() -> None:
    """
    Remove user ownership from video jobs (empty table / fresh DB only).

    Note: This revision does not track whether user_id / ix_video_jobs_user_id
    were newly created or pre-existing before upgrade(). To prevent accidental
    loss of ownership data (including compatible pre-existing columns/indexes),
    downgrade refuses to proceed whenever video_jobs contains any rows.
    """
    if context.is_offline_mode():
        raise RuntimeError(
            "Revision d6a56fea1445 downgrade requires online execution to verify "
            "video_jobs is empty before dropping user_id; offline --sql mode is "
            "not supported."
        )

    connection = op.get_bind()
    inspector = sa.inspect(connection)
    existing_tables = set(inspector.get_table_names())
    if "video_jobs" not in existing_tables:
        raise RuntimeError(
            "Cannot downgrade revision d6a56fea1445: table 'video_jobs' does not exist."
        )

    jobs_id_tbl = sa.table("video_jobs", sa.column("id", sa.String(length=100)))
    row_count = connection.execute(
        sa.select(sa.func.count()).select_from(jobs_id_tbl)
    ).scalar_one()
    if row_count > 0:
        raise RuntimeError(
            f"Refusing to downgrade revision d6a56fea1445: 'video_jobs' contains "
            f"{row_count} row(s) whose user_id ownership data (including any "
            "compatible pre-existing column/index) would be permanently lost."
        )

    existing_indexes = {
        idx["name"] for idx in (inspector.get_indexes("video_jobs") or [])
    }
    existing_cols = {
        col["name"] for col in inspector.get_columns("video_jobs")
    }
    has_index = "ix_video_jobs_user_id" in existing_indexes
    has_col = "user_id" in existing_cols

    if has_index or has_col:
        with op.batch_alter_table("video_jobs", schema=None) as batch_op:
            if has_index:
                batch_op.drop_index("ix_video_jobs_user_id")
            if has_col:
                batch_op.drop_column("user_id")