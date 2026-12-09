import hmac
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram import Bot
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import Base, engine
from . import models
from .api import router
from .bot import dp, configure_webhook, webhook_secret
from .config import settings

bot = Bot(settings.bot_token) if settings.bot_token else None


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if bot is None:
        raise RuntimeError("BOT_TOKEN не задан в Render Environment")
    await configure_webhook(bot)
    app.state.telegram_bot = bot
    try:
        yield
    finally:
        await bot.session.close()


app = FastAPI(title="LDCoin 2.0 API", version="2.0.0", lifespan=lifespan)
app.include_router(router)


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    secret_header: str = Header(default="", alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if not hmac.compare_digest(secret_header, webhook_secret()):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
    payload = await request.json()
    update = Update.model_validate(payload)
    await dp.feed_update(request.app.state.telegram_bot, update)
    return {"ok": True}


web_dir = Path("/app/miniapp")
if not web_dir.exists():
    web_dir = Path(__file__).resolve().parents[2] / "miniapp"
if web_dir.exists():
    app.mount("/assets", StaticFiles(directory=web_dir), name="assets")


@app.get("/")
def index():
    page = web_dir / "index.html"
    if page.exists():
        return FileResponse(page)
    return {"service": "LDCoin 2.0", "docs": "/docs"}
