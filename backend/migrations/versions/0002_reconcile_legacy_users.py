"""Reconcile legacy users tables with the current User model.

This migration is deliberately additive: it keeps existing rows and only
backfills Telegram IDs when a recognizable legacy column is available.
Rows whose Telegram ID cannot be identified remain in place with NULL
telegram_id and can no longer block new registrations.
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_reconcile_legacy_users"
down_revision = "0002_ensure_users_internal_id"
branch_labels = None
depends_on = None


def _columns(bind):
    return {column["name"] for column in sa.inspect(bind).get_columns("users")}


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "users" not in inspector.get_table_names():
        # The initial migration normally creates this table. Keep this
        # migration safe if a database was stamped unexpectedly.
        return

    columns = _columns(bind)

    # Add only columns that are missing. Server defaults also populate
    # existing records without deleting or recreating the table.
    additions = [
        ("id", sa.String(length=36), None),
        ("telegram_id", sa.BigInteger(), None),
        ("username", sa.String(length=64), None),
        ("first_name", sa.String(length=128), sa.text("''")),
        ("last_name", sa.String(length=128), None),
        ("status", sa.String(length=20), sa.text("'active'")),
        ("bank_available_at", sa.DateTime(timezone=True), None),
        ("created_at", sa.DateTime(timezone=True), sa.text("CURRENT_TIMESTAMP")),
        ("last_seen_at", sa.DateTime(timezone=True), sa.text("CURRENT_TIMESTAMP")),
    ]
    for name, column_type, server_default in additions:
        if name not in columns:
            op.add_column(
                "users",
                sa.Column(name, column_type, nullable=True, server_default=server_default),
            )

    columns = _columns(bind)

    # Backfill Telegram IDs from common legacy column names. Only numeric
    # values are copied, so arbitrary text/usernames are never cast.
    aliases = ("tg_id", "telegram_user_id", "telegramid")
    for alias in aliases:
        if alias in columns:
            quoted = '"' + alias.replace('"', '""') + '"'
            bind.execute(sa.text(
                f"""
                UPDATE users
                SET telegram_id = NULLIF({quoted}::text, '')::bigint
                WHERE telegram_id IS NULL
                  AND {quoted} IS NOT NULL
                  AND {quoted}::text ~ '^[0-9]+$'
                """
            ))

    # Give rows without an old primary key a stable internal identifier.
    bind.execute(sa.text(
        "UPDATE users SET id = gen_random_uuid()::text WHERE id IS NULL"
    ))

    # A legacy table may contain duplicate Telegram IDs. Preserve every row,
    # but retain the ID only on the first row so a unique index can be added.
    bind.execute(sa.text(
        """
        WITH duplicates AS (
            SELECT ctid,
                   ROW_NUMBER() OVER (PARTITION BY telegram_id ORDER BY ctid) AS rn
            FROM users
            WHERE telegram_id IS NOT NULL
        )
        UPDATE users AS u
        SET telegram_id = NULL
        FROM duplicates AS d
        WHERE u.ctid = d.ctid AND d.rn > 1
        """
    ))

    # A partial unique index allows legacy rows with unknown Telegram IDs
    # to remain untouched while enforcing uniqueness for registered users.
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("users")}
    if "ix_users_telegram_id" not in indexes:
        op.create_index(
            "ix_users_telegram_id",
            "users",
            ["telegram_id"],
            unique=True,
            postgresql_where=sa.text("telegram_id IS NOT NULL"),
        )

    # Keep id unique for foreign keys even when an older table has a
    # different primary-key definition.
    unique_sets = [
        set(item.get("column_names") or [])
        for item in sa.inspect(bind).get_unique_constraints("users")
    ]
    if {"id"} not in unique_sets:
        id_indexes = [
            item for item in sa.inspect(bind).get_indexes("users")
            if item.get("unique") and set(item.get("column_names") or []) == {"id"}
        ]
        if not id_indexes:
            op.create_index("uq_users_id_legacy", "users", ["id"], unique=True)

    # Fill nullable values in columns that may already have existed in an
    # older schema before enforcing the current model's non-null contract.
    bind.execute(sa.text("""
        UPDATE users
        SET first_name = COALESCE(first_name, ''),
            status = COALESCE(status, 'active'),
            created_at = COALESCE(created_at, CURRENT_TIMESTAMP),
            last_seen_at = COALESCE(last_seen_at, CURRENT_TIMESTAMP)
    """))

    # Make descriptive/timestamp fields non-null. Leave telegram_id nullable
    # for legacy rows where no Telegram identifier can safely be recovered.
    for name in ("id", "first_name", "status", "created_at", "last_seen_at"):
        op.alter_column("users", name, nullable=False)


def downgrade():
    # Intentionally non-destructive: legacy data and added columns are kept.
    # Dropping these columns could destroy data written after this migration.
    pass
