import hashlib
import hmac
import json
import random
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from fastapi import HTTPException
from .config import settings
from .models import User, Profile, UserSettings, UserPrivacy, Wallet, LedgerTransaction, LedgerEntry, WorkState, UsageEvent

JOBS = {
    "courier": {"name": "Курьер", "salary": 1000, "cooldown": 3},
    "barista": {"name": "Бариста", "salary": 3000, "cooldown": 6},
    "engineer": {"name": "Инженер", "salary": 5000, "cooldown": 12},
}
SYSTEM_WALLET_CODE = "SYSTEM_MINT"

def utcnow():
    return datetime.now(timezone.utc)

def log_event(db: Session, user_id: str | None, event_type: str, source="api"):
    db.add(UsageEvent(user_id=user_id, event_type=event_type, source=source))

def get_or_create_user(db: Session, tg_user: dict) -> User:
    user = db.scalar(select(User).where(User.telegram_id == int(tg_user["id"])))
    if user:
        user.username = tg_user.get("username")
        user.first_name = tg_user.get("first_name") or ""
        user.last_name = tg_user.get("last_name")
        user.last_seen_at = utcnow()
        # Legacy accounts may predate profile and wallet creation.
        if user.profile is None:
            user.profile = Profile(display_name=user.first_name)
        if user.wallet is None:
            user.wallet = Wallet(balance=0)
        if db.get(UserSettings, user.id) is None:
            db.add(UserSettings(user_id=user.id))
        if db.get(UserPrivacy, user.id) is None:
            db.add(UserPrivacy(user_id=user.id))
        db.flush()
        return user
    user = User(telegram_id=int(tg_user["id"]), username=tg_user.get("username"),
                first_name=tg_user.get("first_name") or "", last_name=tg_user.get("last_name"))
    db.add(user)
    db.flush()
    user.profile = Profile(display_name=user.first_name)
    user.wallet = Wallet(balance=0)
    db.add_all([UserSettings(user_id=user.id), UserPrivacy(user_id=user.id)])
    log_event(db, user.id, "registration", "telegram")
    db.flush()
    return user

def verify_init_data(init_data: str) -> dict:
    if not settings.bot_token:
        raise HTTPException(503, "Telegram authentication is not configured")
    values = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", None)
    if not received_hash:
        raise HTTPException(401, "Invalid Telegram authorization")
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(values.items()))
    secret = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received_hash):
        raise HTTPException(401, "Invalid Telegram signature")
    auth_date = int(values.get("auth_date", "0"))
    if abs(int(utcnow().timestamp()) - auth_date) > settings.telegram_init_data_max_age:
        raise HTTPException(401, "Telegram authorization expired")
    try:
        return json.loads(values["user"])
    except (KeyError, ValueError):
        raise HTTPException(401, "Telegram user data is missing")

def ensure_system_wallet(db: Session) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.code == SYSTEM_WALLET_CODE))
    if not wallet:
        wallet = Wallet(user_id=None, code=SYSTEM_WALLET_CODE, balance=0)
        db.add(wallet)
        db.flush()
    return wallet

def post_transaction(db: Session, tx_type: str, entries: list[tuple[Wallet, int]], actor_id=None, description="", idempotency_key=None):
    if sum(amount for _, amount in entries) != 0:
        raise ValueError("Transaction entries must sum to zero")
    wallet_ids = sorted({wallet.id for wallet, _ in entries})
    locked = db.scalars(select(Wallet).where(Wallet.id.in_(wallet_ids)).order_by(Wallet.id).with_for_update()).all()
    locked_by_id = {wallet.id: wallet for wallet in locked}
    tx = LedgerTransaction(type=tx_type, actor_user_id=actor_id, description=description, idempotency_key=idempotency_key)
    db.add(tx)
    db.flush()
    for original, amount in entries:
        wallet = locked_by_id[original.id]
        wallet.balance += amount
        if wallet.user_id is not None and wallet.balance < 0:
            raise ValueError("Недостаточно LD Coin")
        db.add(LedgerEntry(transaction_id=tx.id, wallet_id=wallet.id, amount=amount))
    return tx

def credit(db: Session, user: User, amount: int, reason: str, tx_type="reward"):
    if amount <= 0:
        raise ValueError("Amount must be positive")
    system = ensure_system_wallet(db)
    post_transaction(db, tx_type, [(system, -amount), (user.wallet, amount)], user.id, reason)
    log_event(db, user.id, tx_type)

def transfer(db: Session, sender: User, recipient: User, amount: int, gift=False):
    if amount <= 0 or sender.id == recipient.id:
        raise ValueError("Invalid transfer")
    if amount > 200000:
        raise ValueError("Maximum transfer is 200,000 LD")
    post_transaction(db, "gift" if gift else "transfer",
        [(sender.wallet, -amount), (recipient.wallet, amount)], sender.id,
        "Денежный подарок" if gift else "Перевод")
    log_event(db, sender.id, "gift_sent" if gift else "transfer_sent")
    log_event(db, recipient.id, "gift_received" if gift else "transfer_received")

def claim_bank(db: Session, user: User) -> int:
    if user.bank_available_at and user.bank_available_at > utcnow():
        seconds = int((user.bank_available_at - utcnow()).total_seconds())
        raise ValueError(f"Банк будет доступен через {max(1, seconds // 60)} мин.")
    amount = random.randint(15, 100)
    credit(db, user, amount, "Награда команды «банк»", "bank")
    user.bank_available_at = utcnow() + timedelta(hours=3)
    log_event(db, user.id, "bank_claim")
    return amount

def claim_work(db: Session, user: User) -> int:
    state = db.get(WorkState, user.id)
    if not state or not state.job_key:
        raise ValueError("Сначала выбери профессию в Mini App.")
    job = JOBS.get(state.job_key)
    if not job:
        raise ValueError("Эта профессия пока недоступна.")
    now = utcnow()
    cooldown = timedelta(hours=job["cooldown"])
    if state.last_work_at and state.last_work_at + cooldown > now:
        remain = int((state.last_work_at + cooldown - now).total_seconds() // 60)
        raise ValueError(f"Следующая смена будет доступна через {max(1, remain)} мин.")
    amount = job["salary"] + max(0, state.level - 1) * 100
    credit(db, user, amount, f"Зарплата: {job['name']}", "salary")
    state.streak += 1
    state.level = min(50, 1 + state.streak // 5)
    state.last_work_at = now
    log_event(db, user.id, "work_claim")
    return amount

def get_stats(db: Session):
    now = utcnow()
    total_users = db.scalar(select(func.count(User.id))) or 0
    active_today = db.scalar(select(func.count(func.distinct(UsageEvent.user_id))).where(UsageEvent.created_at >= now - timedelta(days=1))) or 0
    events_today = db.scalar(select(func.count(UsageEvent.id)).where(UsageEvent.created_at >= now - timedelta(days=1))) or 0
    rows = db.execute(select(UsageEvent.event_type, func.count(UsageEvent.id)).where(UsageEvent.created_at >= now - timedelta(days=7)).group_by(UsageEvent.event_type)).all()
    recent = db.scalars(select(UsageEvent).where(UsageEvent.created_at >= now - timedelta(days=6)).order_by(UsageEvent.created_at.asc())).all()
    days = {(now - timedelta(days=6-offset)).date().isoformat(): 0 for offset in range(7)}
    for event in recent:
        key = event.created_at.date().isoformat()
        if key in days:
            days[key] += 1
    return {"total_users": total_users, "active_today": active_today, "events_today": events_today,
            "events_7d": [{"event": name, "count": count} for name, count in rows],
            "daily_events": [{"date": day, "count": count} for day, count in days.items()]}
