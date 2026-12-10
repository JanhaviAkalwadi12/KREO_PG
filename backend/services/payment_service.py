from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from backend.models import GuestProfile, Payment, Receipt, RentInvoice
from backend.services.notification_service import notify_all_admins, notify_user
from backend.services.receipt_service import create_receipt_for_payment
from backend.utils.helpers import generate_code, log_activity


def apply_verified_payment(
    db: Session,
    *,
    payment: Payment,
    verified_by_user_id: Optional[int],
    ip_address: Optional[str] = None,
) -> Receipt:
    """Atomically verify a payment, update invoice balances, issue immutable receipt, and notify."""
    guest = db.query(GuestProfile).filter(GuestProfile.id == payment.guest_id).first()
    if not guest:
        raise ValueError("Guest profile not found for payment.")

    invoice = None
    prev_bal = payment.amount
    rem_bal = Decimal("0.00")

    if payment.invoice_id:
        invoice = db.query(RentInvoice).filter(RentInvoice.id == payment.invoice_id).with_for_update().first()
        if not invoice:
            raise ValueError("Linked invoice not found.")
        if invoice.status == "Cancelled":
            raise ValueError("Cannot apply payment to a cancelled invoice.")
        prev_bal = invoice.balance_due
        invoice.paid_amount = (invoice.paid_amount or Decimal("0.00")) + payment.amount
        invoice.balance_due = max(invoice.total_amount - invoice.paid_amount, Decimal("0.00"))
        rem_bal = invoice.balance_due
        if invoice.balance_due == Decimal("0.00"):
            invoice.status = "Paid"
        else:
            invoice.status = "Partial"

    payment.status = "Verified"
    payment.verified_by = verified_by_user_id
    payment.verified_at = datetime.now(timezone.utc)
    db.flush()

    receipt = create_receipt_for_payment(
        db,
        payment=payment,
        guest=guest,
        invoice=invoice,
        previous_balance_snapshot=prev_bal,
        remaining_balance_snapshot=rem_bal,
    )

    notify_user(
        db,
        user_id=guest.user_id,
        title="Payment Confirmed & Receipt Issued",
        message=f"Payment of INR {payment.amount:,.2f} ({payment.payment_mode}) verified. Receipt #{receipt.receipt_number}.",
        category="Payment",
        link_url="/guest/receipts.html",
    )
    notify_all_admins(
        db,
        title=f"Payment Received: {guest.guest_code}",
        message=f"{guest.full_name} ({guest.guest_code}) paid INR {payment.amount:,.2f} via {payment.payment_mode}.",
        category="Payment",
        link_url="/admin/payments.html",
    )
    log_activity(
        db,
        user_id=verified_by_user_id or guest.user_id,
        role="ADMIN" if verified_by_user_id else "GUEST",
        guest_code=guest.guest_code,
        action="PAYMENT_VERIFIED",
        module="Payments",
        record_id=payment.payment_code,
        description=f"Verified payment {payment.payment_code} (INR {payment.amount:,.2f}); issued receipt {receipt.receipt_number}.",
        ip_address=ip_address,
    )
    return receipt


def record_manual_payment(
    db: Session,
    *,
    guest_id: int,
    invoice_id: Optional[int],
    payment_type: str,
    amount: Decimal,
    payment_mode: str,
    reference_number: Optional[str],
    payment_date: date,
    verify_immediately: bool,
    actor_user_id: int,
    actor_role: str,
    notes: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Payment:
    if amount <= Decimal("0.00"):
        raise ValueError("Payment amount must be greater than zero.")

    guest = db.query(GuestProfile).filter(GuestProfile.id == guest_id).first()
    if not guest:
        raise ValueError("Guest not found.")

    if invoice_id is not None:
        inv = db.query(RentInvoice).filter(RentInvoice.id == invoice_id, RentInvoice.guest_id == guest_id).first()
        if not inv:
            raise ValueError("Invoice does not belong to this guest.")

    payment = Payment(
        payment_code=generate_code("PAY"),
        guest_id=guest_id,
        invoice_id=invoice_id,
        payment_type=payment_type,
        amount=amount,
        payment_mode=payment_mode,
        reference_number=reference_number,
        payment_date=payment_date,
        status="Pending Verification",
        notes=notes,
    )
    db.add(payment)
    db.flush()

    if verify_immediately and actor_role == "ADMIN":
        apply_verified_payment(db, payment=payment, verified_by_user_id=actor_user_id, ip_address=ip_address)
    else:
        notify_all_admins(
            db,
            title=f"Payment Verification Needed: {guest.guest_code}",
            message=f"{guest.full_name} submitted {payment_mode} payment of INR {amount:,.2f} (Ref: {reference_number or 'N/A'}).",
            category="Payment",
            link_url="/admin/payments.html",
        )
        log_activity(
            db,
            user_id=actor_user_id,
            role=actor_role,
            guest_code=guest.guest_code,
            action="PAYMENT_RECORDED",
            module="Payments",
            record_id=payment.payment_code,
            description=f"Recorded {payment_mode} payment {payment.payment_code} of INR {amount:,.2f} (pending verification).",
            ip_address=ip_address,
        )
    return payment
