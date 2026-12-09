import asyncio
import logging
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, WebAppInfo
from .config import settings
from .db import SessionLocal
from .services import get_or_create_user, claim_bank, claim_work, get_stats

dp = Dispatcher()

def menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="Банк"), KeyboardButton(text="Баланс")],
        [KeyboardButton(text="Работать"), KeyboardButton(text="Профиль")],
        [KeyboardButton(text="Открыть LDCoin", web_app=WebAppInfo(url=settings.webapp_url))]
    ], resize_keyboard=True)

def load_user(message: Message, db):
    return get_or_create_user(db, message.from_user.model_dump(exclude_none=True))

@dp.message(CommandStart())
async def start(message: Message):
    with SessionLocal() as db:
        user = load_user(message, db)
        db.commit()
        await message.answer(
            f"Добро пожаловать в LDCoin 2.0, {user.first_name or 'пользователь'}!\n"
            "Твой игровой профиль и экономика находятся в одном месте.",
            reply_markup=menu())

@dp.message(Command("bank"))
@dp.message(F.text.casefold() == "банк")
async def bank(message: Message):
    with SessionLocal() as db:
        user = load_user(message, db)
        try:
            amount = claim_bank(db, user); db.commit()
            await message.answer(f"🏦 Банк начислил тебе {amount} LD Coin.\nБаланс: {user.wallet.balance:,} LD".replace(",", " "))
        except ValueError as e:
            db.rollback()
            await message.answer(str(e))

@dp.message(Command("balance"))
@dp.message(F.text.casefold() == "баланс")
async def balance(message: Message):
    with SessionLocal() as db:
        user = load_user(message, db); db.commit()
        await message.answer(f"💜 Твой баланс: {user.wallet.balance:,} LD Coin".replace(",", " "))

@dp.message(Command("work"))
@dp.message(F.text.casefold() == "работать")
async def work(message: Message):
    with SessionLocal() as db:
        user = load_user(message, db)
        try:
            amount = claim_work(db, user); db.commit()
            await message.answer(f"💼 Смена завершена! Получено {amount:,} LD Coin.".replace(",", " "))
        except ValueError as e:
            db.rollback()
            await message.answer(str(e))

@dp.message(F.text.casefold() == "профиль")
async def profile(message: Message):
    with SessionLocal() as db:
        user = load_user(message, db); db.commit()
        await message.answer(f"👤 {user.profile.display_name or user.first_name}\nУровень: {user.profile.level}\nБаланс: {user.wallet.balance:,} LD".replace(",", " "))

@dp.message(Command("stats"))
async def stats(message: Message):
    if message.from_user.id != settings.owner_id:
        return
    with SessionLocal() as db:
        data = get_stats(db)
        await message.answer(f"📊 LDCoin — статистика\nВсего пользователей: {data['total_users']}\nАктивных за сутки: {data['active_today']}\nДействий за сутки: {data['events_today']}")

async def main():
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN не задан в .env")
    bot = Bot(settings.bot_token)
    try:
        identity = await bot.get_me()
    except TelegramUnauthorizedError as exc:
        await bot.session.close()
        raise RuntimeError(
            "Telegram rejected BOT_TOKEN. Set a valid token from @BotFather in the Render environment, then redeploy."
        ) from exc
    print(f"LDCoin bot authorized: @{identity.username} (id={identity.id})", flush=True)
    # Polling cannot coexist with a webhook; remove any stale webhook before getUpdates.
    await bot.delete_webhook(drop_pending_updates=False)
    print("Telegram webhook cleared; starting long polling...", flush=True)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    except Exception:
        logging.exception("Telegram polling stopped with an error")
        raise
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
