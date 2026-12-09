"""Add preference columns missing from pre-existing user preference tables.

Older databases may already contain user_settings/user_privacy tables with
only part of the current schema. create_all() does not alter existing tables,
so this migration adds missing columns without dropping or rewriting data.
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_reconcile_user_preferences"
down_revision = "0003_relax_legacy_user_id"
branch_labels = None
depends_on = None


def _ensure_columns(table_name, definitions):
    bind = op.get_bind()
    if table_name not in sa.inspect(bind).get_table_names():
        return

    existing = {column["name"] for column in sa.inspect(bind).get_columns(table_name)}
    for name, column_type, server_default in definitions:
        if name in existing:
            continue
        op.add_column(
            table_name,
            sa.Column(
                name,
                column_type,
                nullable=True,
                server_default=server_default,
            ),
        )


def upgrade():
    # Keep defaults aligned with app/app/models.py.
    _ensure_columns("user_settings", [
        ("language", sa.String(length=10), sa.text("'ru'")),
        ("theme", sa.String(length=20), sa.text("'light'")),
        ("sound_enabled", sa.Boolean(), sa.text("TRUE")),
        ("animations_enabled", sa.Boolean(), sa.text("TRUE")),
    ])

    _ensure_columns("user_privacy", [
        ("show_balance", sa.Boolean(), sa.text("TRUE")),
        ("show_inventory", sa.Boolean(), sa.text("TRUE")),
        ("show_pets", sa.Boolean(), sa.text("TRUE")),
        ("show_achievements", sa.Boolean(), sa.text("TRUE")),
        ("show_stats", sa.Boolean(), sa.text("TRUE")),
    ])


def downgrade():
    # Additive compatibility migration: keep columns and user preference data.
    pass
