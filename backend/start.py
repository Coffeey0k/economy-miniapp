"""Run the FastAPI app and Telegram bot in one Render Web Service."""

import asyncio
import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from app.bot import main as run_bot


def migrate_database():
    backend_dir = Path(__file__).resolve().parent
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "migrations"))
    command.upgrade(config, "head")


async def run_api():
    config = uvicorn.Config(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        log_level="info",
    )
    server = uvicorn.Server(config)
    await server.serve()


async def main():
    migrate_database()
    print("Starting LDCoin API and Telegram bot...", flush=True)
    await asyncio.gather(run_api(), run_bot())


if __name__ == "__main__":
    asyncio.run(main())
