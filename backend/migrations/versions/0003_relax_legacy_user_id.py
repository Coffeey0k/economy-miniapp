"""Allow current User inserts when an obsolete legacy user_id column remains.

The current ORM identifies users by the UUID-like users.id and Telegram's
users.telegram_id. Some upgraded databases still contain an older users.user_id
column declared NOT NULL. New ORM inserts do not write that legacy field, so
PostgreSQL rejects otherwise valid registrations. Keep the column and all
existing values, but allow NULL for newly-created rows.
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_relax_legacy_user_id"
down_revision = "0002_reconcile_legacy_users"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if "users" not in sa.inspect(bind).get_table_names():
        return

    columns = {column["name"]: column for column in sa.inspect(bind).get_columns("users")}
    legacy = columns.get("user_id")
    if legacy is not None and not legacy.get("nullable", True):
        op.alter_column(
            "users",
            "user_id",
            existing_type=legacy["type"],
            existing_nullable=False,
            nullable=True,
        )


def downgrade():
    # Deliberately keep user_id nullable. Reinstating NOT NULL would make
    # registrations fail again and could reject rows created after upgrade.
    pass
