from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import GuestProfile, Payment, Receipt, RentInvoice, Room, RoomAllocation
from backend.utils.helpers import generate_code, get_system_setting, log_activity
from backend.utils.pdf_generator import generate_receipt_pdf


def create_receipt_for_payment(
    db: Session,
    *,
    payment: Payment,
    guest: GuestProfile,
    invoice: Optional[RentInvoice] = None,
    previous_balance_snapshot: Optional[Decimal] = None,
    remaining_balance_snapshot: Optional[Decimal] = None,
) -> Receipt:
    existing = db.query(Receipt).filter(Receipt.payment_id == payment.id).first()
    if existing:
        return existing

    alloc = (
        db.query(RoomAllocation)
        .filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True))
        .first()
    )
    room_num = None
    if alloc:
        room = db.query(Room).filter(Room.id == alloc.room_id).first()
        if room:
            room_num = room.room_number

    period = invoice.billing_month if invoice else payment.payment_date.strftime("%Y-%m")
    rent_amt = invoice.total_amount if invoice else payment.amount
    prev_bal = previous_balance_snapshot if previous_balance_snapshot is not None else (
        (invoice.balance_due + payment.amount) if invoice else payment.amount
    )
    rem_bal = remaining_balance_snapshot if remaining_balance_snapshot is not None else (
        invoice.balance_due if invoice else Decimal("0.00")
    )

    receipt = Receipt(
        receipt_number=generate_code("RCP"),
        payment_id=payment.id,
        guest_id=guest.id,
        guest_code=guest.guest_code,
        guest_name=guest.full_name,
        room_number=room_num,
        payment_period=period,
        rent_amount=rent_amt,
        previous_balance=prev_bal,
        amount_paid=payment.amount,
        remaining_balance=max(rem_bal, Decimal("0.00")),
        payment_mode=payment.payment_mode,
        transaction_reference=payment.reference_number or payment.payment_code,
        status="Issued",
    )
    db.add(receipt)
    db.flush()
    return receipt


def cancel_receipt(
    db: Session,
    *,
    receipt: Receipt,
    admin_user_id: int,
    reason: str,
    ip_address: Optional[str] = None,
) -> Receipt:
    if receipt.status == "Cancelled":
        raise ValueError("Receipt is already cancelled.")
    receipt.status = "Cancelled"
    receipt.cancellation_reason = reason.strip()
    receipt.cancelled_by = admin_user_id
    receipt.cancelled_at = datetime.now(timezone.utc)
    log_activity(
        db,
        user_id=admin_user_id,
        role="ADMIN",
        guest_code=receipt.guest_code,
        action="RECEIPT_CANCELLED",
        module="Receipts",
        record_id=receipt.receipt_number,
        description=f"Cancelled receipt {receipt.receipt_number}: {reason.strip()}",
        ip_address=ip_address,
    )
    return receipt


def render_receipt_pdf_bytes(db: Session, receipt: Receipt) -> bytes:
    settings = get_settings()
    payment = db.query(Payment).filter(Payment.id == receipt.payment_id).first()
    data: Dict[str, Any] = {
        "pg_name": get_system_setting(db, "pg_name", settings.PG_NAME),
        "pg_address": get_system_setting(db, "pg_address", settings.PG_ADDRESS),
        "pg_phone": get_system_setting(db, "pg_phone", settings.PG_PHONE),
        "pg_email": get_system_setting(db, "pg_email", settings.PG_EMAIL),
        "receipt_number": receipt.receipt_number,
        "status": receipt.status,
        "cancellation_reason": receipt.cancellation_reason,
        "guest_code": receipt.guest_code,
        "guest_name": receipt.guest_name,
        "room_number": receipt.room_number,
        "payment_date": payment.payment_date.isoformat() if payment else receipt.issued_at.date().isoformat(),
        "payment_period": receipt.payment_period,
        "rent_amount": receipt.rent_amount,
        "previous_balance": receipt.previous_balance,
        "amount_paid": receipt.amount_paid,
        "remaining_balance": receipt.remaining_balance,
        "payment_mode": receipt.payment_mode,
        "transaction_reference": receipt.transaction_reference,
        "issued_at": receipt.issued_at.strftime("%Y-%m-%d %H:%M UTC"),
    }
    return generate_receipt_pdf(data)
