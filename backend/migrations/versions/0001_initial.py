"""Create the initial schema, adapting a pre-existing legacy users table."""
import sqlalchemy as sa
from alembic import op
from app.db import Base
from app import models

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def _ensure_users_id(bind):
    inspector = sa.inspect(bind)
    if "users" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("users")}
    if "id" not in columns:
        op.add_column("users", sa.Column("id", sa.String(length=36), nullable=True))

    op.execute(sa.text(
        "UPDATE users SET id = gen_random_uuid()::text WHERE id IS NULL"
    ))
    op.alter_column("users", "id", existing_type=sa.String(length=36), nullable=False)

    inspector = sa.inspect(bind)
    unique_columns = [
        set(item.get("column_names") or [])
        for item in inspector.get_unique_constraints("users")
    ]
    primary_columns = set((inspector.get_pk_constraint("users") or {}).get("constrained_columns") or [])
    if {"id"} not in unique_columns and primary_columns != {"id"}:
        op.create_unique_constraint("uq_users_id", "users", ["id"])


def upgrade():
    bind = op.get_bind()
    _ensure_users_id(bind)
    Base.metadata.create_all(bind=bind)


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())
