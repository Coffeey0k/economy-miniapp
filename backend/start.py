"""Run the FastAPI app and Telegram bot in one Render Web Service."""

import asyncio
import os
import logging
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
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    migrate_database()
    print("Database migrations completed.", flush=True)
    print("Starting LDCoin API and Telegram bot in the same service...", flush=True)
    api_task = asyncio.create_task(run_api(), name="fastapi")
    bot_task = asyncio.create_task(run_bot(), name="telegram-bot")
    try:
        done, pending = await asyncio.wait(
            {api_task, bot_task}, return_when=asyncio.FIRST_EXCEPTION
        )
        for task in done:
            error = task.exception()
            if error:
                logging.error("%s task failed: %s", task.get_name(), error, exc_info=(type(error), error, error.__traceback__))
                raise error
        # A clean stop of either long-running process should stop the container too.
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    finally:
        for task in (api_task, bot_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(api_task, bot_task, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
