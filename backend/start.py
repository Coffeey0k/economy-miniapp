"""Render entry point: migrate the database, then start the Telegram bot."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.bot import main


def migrate_database():
    backend_dir = Path(__file__).resolve().parent
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    migrate_database()
    asyncio.run(main())
