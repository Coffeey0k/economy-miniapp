from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.db import Base
from app.models import User, Profile, Wallet, LedgerTransaction, LedgerEntry
from app.services import credit, transfer

def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()

def make_user(db, tg_id):
    user = User(telegram_id=tg_id, first_name="Test")
    db.add(user)
    db.flush()
    user.profile = Profile(display_name="Test")
    user.wallet = Wallet(balance=0)
    db.flush()
    return user

def test_credit_and_transfer_ledger_balances():
    db = make_db()
    sender = make_user(db, 1001)
    recipient = make_user(db, 1002)
    credit(db, sender, 500, "test reward")
    transfer(db, sender, recipient, 125)
    db.commit()
    assert sender.wallet.balance == 375
    assert recipient.wallet.balance == 125
    for tx in db.scalars(select(LedgerTransaction)).all():
        entries = db.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == tx.id)).all()
        assert sum(entry.amount for entry in entries) == 0

def test_transfer_rejects_insufficient_funds():
    db = make_db()
    sender = make_user(db, 1003)
    recipient = make_user(db, 1004)
    try:
        transfer(db, sender, recipient, 1)
        assert False, "transfer should fail"
    except ValueError as exc:
        assert "Недостаточно" in str(exc)
