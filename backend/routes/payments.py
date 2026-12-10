from datetime import date, datetime, timezone
from decimal import Decimal
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
import razorpay
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.dependencies import get_client_ip, get_current_user, require_admin, require_guest
from backend.models import (
    DepositTransaction,
    GuestProfile,
    Payment,
    PaymentTransaction,
    RentInvoice,
    SecurityDeposit,
    User,
)
from backend.schemas import (
    PaymentCreateRequest,
    RazorpayOrderRequest,
    RazorpayVerifyRequest,
    SecurityDepositCreate,
    SecurityDepositSettle,
)
from backend.security import verify_razorpay_payment_signature, verify_razorpay_signature
from backend.services.notification_service import notify_all_admins, notify_user
from backend.services.payment_service import apply_verified_payment, record_manual_payment
from backend.utils.helpers import generate_code, get_system_setting, log_activity
from backend.utils.pdf_generator import generate_deposit_settlement_pdf

router = APIRouter(prefix="/api/payments", tags=["Payments & Deposits"])


@router.get("/my")
def get_my_payments(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    rows = (
        db.query(Payment)
        .filter(Payment.guest_id == guest.id)
        .order_by(Payment.payment_date.desc(), Payment.id.desc())
        .all()
    )
    return [
        {
            "id": p.id,
            "payment_code": p.payment_code,
            "invoice_id": p.invoice_id,
            "payment_type": p.payment_type,
            "amount": float(p.amount),
            "payment_mode": p.payment_mode,
            "reference_number": p.reference_number,
            "payment_date": p.payment_date.isoformat(),
            "status": p.status,
            "notes": p.notes,
        }
        for p in rows
    ]


@router.post("", status_code=201)
def create_payment(
    payload: PaymentCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == "ADMIN":
        if user.must_change_password:
            raise HTTPException(status_code=403, detail="Password change required.")
        if not payload.guest_id:
            raise HTTPException(status_code=400, detail="guest_id is required.")
        target_guest_id = payload.guest_id
        verify_now = payload.verify_immediately
    else:
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest:
            raise HTTPException(status_code=404, detail="Guest profile not found.")
        target_guest_id = guest.id
        # Guests can NEVER verify their own payment directly
        verify_now = False

    try:
        payment = record_manual_payment(
            db,
            guest_id=target_guest_id,
            invoice_id=payload.invoice_id,
            payment_type=payload.payment_type,
            amount=payload.amount,
            payment_mode=payload.payment_mode,
            reference_number=payload.reference_number,
            payment_date=payload.payment_date,
            verify_immediately=verify_now,
            actor_user_id=user.id,
            actor_role=user.role,
            notes=payload.notes,
            ip_address=get_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    db.commit()
    return {
        "id": payment.id,
        "payment_code": payment.payment_code,
        "status": payment.status,
    }


@router.get("")
def list_payments(
    status_filter: Optional[str] = None,
    payment_mode: Optional[str] = None,
    guest_code: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Payment, GuestProfile).join(GuestProfile, GuestProfile.id == Payment.guest_id)
    if status_filter:
        q = q.filter(Payment.status == status_filter)
    if payment_mode:
        q = q.filter(Payment.payment_mode == payment_mode)
    if guest_code:
        q = q.filter(GuestProfile.guest_code == guest_code.strip().upper())

    rows = q.order_by(Payment.payment_date.desc(), Payment.id.desc()).all()
    return [
        {
            "id": p.id,
            "payment_code": p.payment_code,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "invoice_id": p.invoice_id,
            "payment_type": p.payment_type,
            "amount": float(p.amount),
            "payment_mode": p.payment_mode,
            "reference_number": p.reference_number,
            "payment_date": p.payment_date.isoformat(),
            "status": p.status,
            "notes": p.notes,
        }
        for p, g in rows
    ]


@router.post("/{payment_id}/verify")
def verify_payment(
    payment_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    payment = db.query(Payment).filter(Payment.id == payment_id).with_for_update().first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if payment.status == "Verified":
        raise HTTPException(status_code=400, detail="Payment is already verified.")
    try:
        receipt = apply_verified_payment(
            db,
            payment=payment,
            verified_by_user_id=admin.id,
            ip_address=get_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.commit()
    return {"message": "Payment verified and receipt issued", "receipt_number": receipt.receipt_number}


@router.post("/{payment_id}/reject")
def reject_payment(
    payment_id: int,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if payment.status == "Verified":
        raise HTTPException(status_code=400, detail="Verified payments cannot be rejected; issue a refund or cancel receipt.")
    payment.status = "Failed"
    guest = db.query(GuestProfile).filter(GuestProfile.id == payment.guest_id).first()
    if guest:
        notify_user(
            db,
            user_id=guest.user_id,
            title="Payment Verification Failed",
            message=f"Payment {payment.payment_code} could not be verified. Please contact PG administration.",
            category="Payment",
            link_url="/guest/payments.html",
        )
        notify_all_admins(
            db,
            title=f"Failed Payment: {guest.guest_code}",
            message=f"Payment {payment.payment_code} marked as Failed.",
            category="Payment",
            link_url="/admin/payments.html",
        )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="PAYMENT_FAILED",
        module="Payments",
        record_id=payment.payment_code,
        description=f"Marked payment {payment.payment_code} as Failed.",
        status="Failed",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Payment marked as Failed"}


# ==================== RAZORPAY ONLINE GATEWAY ====================

@router.post("/razorpay/create-order")
def create_razorpay_order(
    payload: RazorpayOrderRequest,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(
            status_code=503,
            detail="Online payment gateway (Razorpay) is not configured. Please pay via UPI/Bank Transfer and submit reference.",
        )
    _, guest = auth
    if payload.invoice_id:
        inv = db.query(RentInvoice).filter(RentInvoice.id == payload.invoice_id, RentInvoice.guest_id == guest.id).first()
        if not inv:
            raise HTTPException(status_code=404, detail="Invoice not found.")

    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    amount_paise = int(payload.amount * 100)
    order = client.order.create({
        "amount": amount_paise,
        "currency": "INR",
        "receipt": generate_code("ORD"),
        "notes": {"guest_code": guest.guest_code, "invoice_id": str(payload.invoice_id or "")},
    })
    txn = PaymentTransaction(
        guest_id=guest.id,
        invoice_id=payload.invoice_id,
        gateway_name="Razorpay",
        gateway_order_id=order["id"],
        amount=payload.amount,
        currency="INR",
        status="Created",
    )
    db.add(txn)
    db.commit()
    return {"order_id": order["id"], "amount_paise": amount_paise, "currency": "INR", "key_id": settings.RAZORPAY_KEY_ID}


@router.post("/razorpay/verify")
def verify_razorpay_checkout(
    payload: RazorpayVerifyRequest,
    request: Request,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    _, guest = auth
    txn = (
        db.query(PaymentTransaction)
        .filter(
            PaymentTransaction.gateway_order_id == payload.razorpay_order_id,
            PaymentTransaction.guest_id == guest.id,
        )
        .first()
    )
    if not txn:
        raise HTTPException(status_code=404, detail="Gateway order not found.")
    if not verify_razorpay_payment_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        settings.RAZORPAY_KEY_SECRET,
    ):
        txn.status = "Failed"
        db.commit()
        raise HTTPException(status_code=400, detail="Payment signature verification failed.")

    if txn.status == "Captured" and txn.payment_id:
        return {"message": "Payment already verified."}

    payment = Payment(
        payment_code=generate_code("PAY"),
        guest_id=guest.id,
        invoice_id=txn.invoice_id,
        payment_type="Rent",
        amount=txn.amount,
        payment_mode="Online Gateway",
        reference_number=payload.razorpay_payment_id,
        payment_date=date.today(),
        status="Pending Verification",
    )
    db.add(payment)
    db.flush()

    txn.gateway_payment_id = payload.razorpay_payment_id
    txn.payment_id = payment.id
    txn.status = "Captured"

    receipt = apply_verified_payment(db, payment=payment, verified_by_user_id=None, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Payment verified", "receipt_number": receipt.receipt_number}


@router.post("/razorpay/webhook")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    body = await request.body()
    sig = request.headers.get("X-Razorpay-Signature", "")
    if not verify_razorpay_signature(body, sig, settings.RAZORPAY_WEBHOOK_SECRET):
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    event_data = json.loads(body.decode("utf-8"))
    event_type = event_data.get("event", "")
    pay_entity = event_data.get("payload", {}).get("payment", {}).get("entity", {})
    order_id = pay_entity.get("order_id")
    payment_id = pay_entity.get("id")

    if order_id:
        txn = db.query(PaymentTransaction).filter(PaymentTransaction.gateway_order_id == order_id).first()
        if txn:
            txn.raw_event = body.decode("utf-8")[:4000]
            if event_type == "payment.captured" and txn.status != "Captured":
                payment = Payment(
                    payment_code=generate_code("PAY"),
                    guest_id=txn.guest_id,
                    invoice_id=txn.invoice_id,
                    payment_type="Rent",
                    amount=txn.amount,
                    payment_mode="Online Gateway",
                    reference_number=payment_id,
                    payment_date=date.today(),
                    status="Pending Verification",
                )
                db.add(payment)
                db.flush()
                txn.payment_id = payment.id
                txn.gateway_payment_id = payment_id
                txn.status = "Captured"
                apply_verified_payment(db, payment=payment, verified_by_user_id=None)
            elif event_type == "payment.failed":
                txn.status = "Failed"
            db.commit()
    return {"status": "ok"}


# ==================== SECURITY DEPOSITS ====================

@router.get("/deposits/my")
def get_my_deposits(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    rows = db.query(SecurityDeposit).filter(SecurityDeposit.guest_id == guest.id).all()
    return [
        {
            "id": d.id,
            "deposit_code": d.deposit_code,
            "amount_collected": float(d.amount_collected),
            "collected_date": d.collected_date.isoformat(),
            "payment_mode": d.payment_mode,
            "payment_reference": d.payment_reference,
            "deductions_amount": float(d.deductions_amount),
            "damage_charges": float(d.damage_charges),
            "outstanding_dues_adjusted": float(d.outstanding_dues_adjusted),
            "refunded_amount": float(d.refunded_amount),
            "refund_eligible": d.refund_eligible,
            "status": d.status,
            "settlement_notes": d.settlement_notes,
        }
        for d in rows
    ]


@router.get("/deposits")
def list_deposits(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(SecurityDeposit, GuestProfile)
        .join(GuestProfile, GuestProfile.id == SecurityDeposit.guest_id)
        .order_by(SecurityDeposit.id.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "deposit_code": d.deposit_code,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "amount_collected": float(d.amount_collected),
            "collected_date": d.collected_date.isoformat(),
            "payment_mode": d.payment_mode,
            "payment_reference": d.payment_reference,
            "deductions_amount": float(d.deductions_amount),
            "damage_charges": float(d.damage_charges),
            "outstanding_dues_adjusted": float(d.outstanding_dues_adjusted),
            "refunded_amount": float(d.refunded_amount),
            "refund_eligible": d.refund_eligible,
            "status": d.status,
            "settlement_notes": d.settlement_notes,
        }
        for d, g in rows
    ]


@router.post("/deposits", status_code=201)
def record_deposit(
    payload: SecurityDepositCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest = db.query(GuestProfile).filter(GuestProfile.id == payload.guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found.")
    dep = SecurityDeposit(
        deposit_code=generate_code("DEP"),
        guest_id=guest.id,
        amount_collected=payload.amount_collected,
        collected_date=payload.collected_date,
        payment_mode=payload.payment_mode,
        payment_reference=payload.payment_reference,
        status="Held",
    )
    db.add(dep)
    db.flush()
    db.add(
        DepositTransaction(
            deposit_id=dep.id,
            txn_type="Collection",
            amount=payload.amount_collected,
            reference_number=payload.payment_reference,
            created_by=admin.id,
        )
    )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code,
        action="DEPOSIT_COLLECTED",
        module="Deposits",
        record_id=dep.deposit_code,
        description=f"Collected security deposit {dep.deposit_code} (INR {dep.amount_collected:.2f}).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": dep.id, "deposit_code": dep.deposit_code}


@router.post("/deposits/{deposit_id}/settle")
def settle_deposit(
    deposit_id: int,
    payload: SecurityDepositSettle,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    dep = db.query(SecurityDeposit).filter(SecurityDeposit.id == deposit_id).first()
    if not dep:
        raise HTTPException(status_code=404, detail="Deposit record not found.")

    total_allocated = (
        payload.deductions_amount
        + payload.damage_charges
        + payload.outstanding_dues_adjusted
        + payload.refunded_amount
    )
    if total_allocated > dep.amount_collected:
        raise HTTPException(status_code=400, detail="Sum of deductions and refund cannot exceed collected deposit.")

    dep.deductions_amount = payload.deductions_amount
    dep.damage_charges = payload.damage_charges
    dep.outstanding_dues_adjusted = payload.outstanding_dues_adjusted
    dep.refunded_amount = payload.refunded_amount
    dep.refund_eligible = payload.refund_eligible
    dep.settlement_notes = payload.settlement_notes
    dep.settled_at = datetime.now(timezone.utc)
    dep.status = "Settled" if total_allocated == dep.amount_collected else "Partially Settled"

    db.add(
        DepositTransaction(
            deposit_id=dep.id,
            txn_type="Refund",
            amount=payload.refunded_amount,
            reference_number=payload.reference_number,
            notes=payload.settlement_notes,
            created_by=admin.id,
        )
    )
    guest = db.query(GuestProfile).filter(GuestProfile.id == dep.guest_id).first()
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="DEPOSIT_SETTLED",
        module="Deposits",
        record_id=dep.deposit_code,
        description=f"Settled deposit {dep.deposit_code}: refund INR {dep.refunded_amount:.2f}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Deposit settlement saved", "status": dep.status}


@router.get("/deposits/{deposit_id}/pdf")
def download_deposit_pdf(
    deposit_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dep = db.query(SecurityDeposit).filter(SecurityDeposit.id == deposit_id).first()
    if not dep:
        raise HTTPException(status_code=404, detail="Deposit record not found.")
    guest = db.query(GuestProfile).filter(GuestProfile.id == dep.guest_id).first()
    if user.role == "GUEST" and guest.user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied to another guest's deposit statement.")

    settings = get_settings()
    net_refund = max(
        dep.amount_collected - dep.deductions_amount - dep.damage_charges - dep.outstanding_dues_adjusted,
        Decimal("0.00"),
    )
    pdf_bytes = generate_deposit_settlement_pdf(
        {
            "pg_name": get_system_setting(db, "pg_name", settings.PG_NAME),
            "deposit_code": dep.deposit_code,
            "guest_code": guest.guest_code,
            "guest_name": guest.full_name,
            "collected_date": dep.collected_date.isoformat(),
            "amount_collected": dep.amount_collected,
            "damage_charges": dep.damage_charges,
            "deductions_amount": dep.deductions_amount,
            "outstanding_dues_adjusted": dep.outstanding_dues_adjusted,
            "net_refund": net_refund,
            "status": dep.status,
            "settlement_notes": dep.settlement_notes,
        }
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dep.deposit_code}.pdf"'},
    )
