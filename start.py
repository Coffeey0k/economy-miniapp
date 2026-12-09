"""Run the LDCoin API and Telegram webhook in one Render Web Service."""

import logging
import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config


def migrate_database():
    backend_dir = Path(__file__).resolve().parent
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(config, "head")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    migrate_database()
    logging.info("Database migrations completed.")
    logging.info("Starting LDCoin API with Telegram webhook (long polling disabled).")
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        log_level="info",
    )


if __name__ == "__main__":
    main()
