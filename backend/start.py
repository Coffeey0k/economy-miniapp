"""Render background-worker entry point for the Telegram bot."""

import asyncio

from app.bot import main


if __name__ == "__main__":
    asyncio.run(main())
