"""Supply values for the obsolete legacy users.user_id primary key.

The current ORM writes users.id and users.telegram_id, not the old user_id
column. In upgraded databases user_id can still be the primary key, so it
cannot be made nullable. Preserve the legacy primary key and its existing
values, and give the column a database-generated default for new ORM inserts.
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_relax_legacy_user_id"
down_revision = "0002_reconcile_legacy_users"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "users" not in inspector.get_table_names():
        return

    columns = {column["name"]: column for column in inspector.get_columns("users")}
    legacy = columns.get("user_id")
    if legacy is None:
        return

    # ORM inserts omit this retired column. A server default lets the legacy
    # primary key remain intact while new rows continue to be insertable.
    column_type = legacy["type"]
    if isinstance(column_type, sa.Integer):
        sequence = "users_user_id_legacy_seq"
        op.execute(sa.text(f"CREATE SEQUENCE IF NOT EXISTS {sequence}"))
        op.execute(sa.text(
            f"SELECT setval('{sequence}', "
            f"COALESCE((SELECT MAX(user_id) FROM users), 0) + 1, false)"
        ))
        op.execute(sa.text(
            f"ALTER TABLE users ALTER COLUMN user_id "
            f"SET DEFAULT nextval('{sequence}')"
        ))
        op.execute(sa.text(
            f"ALTER SEQUENCE {sequence} OWNED BY users.user_id"
        ))
    elif isinstance(column_type, sa.Uuid):
        op.alter_column(
            "users", "user_id",
            existing_type=column_type,
            server_default=sa.text("gen_random_uuid()"),
        )
    elif isinstance(column_type, (sa.String, sa.Text)):
        op.alter_column(
            "users", "user_id",
            existing_type=column_type,
            server_default=sa.text("gen_random_uuid()::text"),
        )
    else:
        raise RuntimeError(
            "Unsupported legacy users.user_id type "
            f"{column_type!s}; cannot safely generate a default."
        )


def downgrade():
    # Keep the generated default: removing it would break inserts against
    # databases whose legacy user_id primary key is no longer ORM-managed.
    pass
