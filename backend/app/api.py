from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User, WorkState, Pet, InventoryItem, ShopItem, MarketListing, Friendship, Quest, Notification
from .services import verify_init_data, get_or_create_user, log_event, claim_bank, claim_work, transfer, get_stats, JOBS, credit

router = APIRouter(prefix="/api")

def current_user(x_telegram_init_data: str = Header(default=""), db: Session = Depends(get_db)):
    tg = verify_init_data(x_telegram_init_data)
    user = get_or_create_user(db, tg)
    db.commit()
    db.refresh(user)
    return user

class TransferBody(BaseModel):
    recipient_telegram_id: int
    amount: int = Field(gt=0, le=200000)

class JobBody(BaseModel):
    job_key: str

class OwnerCreditBody(BaseModel):
    telegram_id: int
    amount: int = Field(gt=0, le=10000000)
    reason: str = Field(min_length=3, max_length=200)

def require_owner(user: User):
    if not settings.owner_id or user.telegram_id != settings.owner_id:
        raise HTTPException(403, "Доступ только владельцу")

@router.get("/health")
def health():
    return {"status": "ok", "service": "ldcoin-api"}

@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    log_event(db, user.id, "miniapp_open")
    db.commit()
    state = db.get(WorkState, user.id)
    pets = db.query(Pet).filter(Pet.user_id == user.id).all()
    return {"telegram_id": user.telegram_id, "name": user.profile.display_name or user.first_name,
            "username": user.username, "balance": user.wallet.balance, "level": user.profile.level,
            "xp": user.profile.xp, "job": state.job_key if state else None,
            "job_level": state.level if state else 1, "streak": state.streak if state else 0,
            "pets": len(pets), "active_pets": sum(p.active for p in pets),
            "is_owner": bool(settings.owner_id and user.telegram_id == settings.owner_id)}

@router.post("/bank")
def bank(user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        amount = claim_bank(db, user); db.commit()
        return {"ok": True, "amount": amount, "balance": user.wallet.balance}
    except ValueError as e:
        db.rollback(); raise HTTPException(400, str(e))

@router.post("/work")
def work(user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        amount = claim_work(db, user); db.commit()
        return {"ok": True, "amount": amount, "balance": user.wallet.balance}
    except ValueError as e:
        db.rollback(); raise HTTPException(400, str(e))

@router.get("/jobs")
def jobs(user: User = Depends(current_user)):
    return [{"key": k, **v} for k, v in JOBS.items()]

@router.post("/jobs/select")
def select_job(body: JobBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.job_key not in JOBS:
        raise HTTPException(404, "Профессия не найдена")
    state = db.get(WorkState, user.id)
    if not state:
        state = WorkState(user_id=user.id)
        db.add(state)
    if not state.job_key:
        if user.wallet.balance < 1000:
            raise HTTPException(400, "Для устройства нужно 1 000 LD")
        from .services import ensure_system_wallet, post_transaction
        system = ensure_system_wallet(db)
        post_transaction(db, "job_entry", [(user.wallet, -1000), (system, 1000)], user.id, "Устройство на работу")
    elif state.job_key != body.job_key:
        raise HTTPException(400, "Сначала уволься с текущей работы; смена профессии будет доступна после периода ожидания.")
    state.job_key = body.job_key
    db.commit()
    return {"ok": True, "job": body.job_key}

@router.post("/transfers")
def make_transfer(body: TransferBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    recipient = db.scalar(select(User).where(User.telegram_id == body.recipient_telegram_id))
    if not recipient:
        raise HTTPException(404, "Получатель ещё не зарегистрирован")
    try:
        transfer(db, user, recipient, body.amount); db.commit()
        return {"ok": True, "balance": user.wallet.balance}
    except ValueError as e:
        db.rollback(); raise HTTPException(400, str(e))

@router.get("/pets")
def pets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": p.id, "name": p.name, "rarity": p.rarity, "income_per_hour": p.income_per_hour, "active": p.active}
            for p in db.scalars(select(Pet).where(Pet.user_id == user.id)).all()]

@router.get("/inventory")
def inventory(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": i.id, "key": i.item_key, "name": i.name, "quantity": i.quantity}
            for i in db.scalars(select(InventoryItem).where(InventoryItem.user_id == user.id)).all()]

@router.get("/shop")
def shop(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"key": i.item_key, "name": i.name, "category": i.category, "price": i.price}
            for i in db.scalars(select(ShopItem).where(ShopItem.active.is_(True))).all()]

@router.get("/market")
def market(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": i.id, "title": i.title, "quantity": i.quantity, "unit_price": i.unit_price}
            for i in db.scalars(select(MarketListing).where(MarketListing.status == "active")).all()]

@router.get("/friends")
def friends(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": f.id, "requester_id": f.requester_id, "addressee_id": f.addressee_id, "status": f.status}
            for f in db.scalars(select(Friendship).where((Friendship.requester_id == user.id) | (Friendship.addressee_id == user.id))).all()]

@router.get("/quests")
def quests(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": q.id, "title": q.title, "description": q.description, "reward_coins": q.reward_coins}
            for q in db.scalars(select(Quest).where(Quest.active.is_(True))).all()]

@router.get("/notifications")
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": n.id, "category": n.category, "title": n.title, "body": n.body, "is_read": n.is_read}
            for n in db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(50)).all()]

@router.get("/admin/stats")
def admin_stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_owner(user)
    log_event(db, user.id, "owner_stats_view")
    db.commit()
    return get_stats(db)

@router.post("/admin/credit")
def admin_credit(body: OwnerCreditBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_owner(user)
    target = db.scalar(select(User).where(User.telegram_id == body.telegram_id))
    if not target:
        raise HTTPException(404, "Пользователь не найден")
    try:
        credit(db, target, body.amount, body.reason, "admin_credit")
        log_event(db, user.id, "admin_credit")
        db.commit()
        return {"ok": True, "target": target.telegram_id, "balance": target.wallet.balance}
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))
