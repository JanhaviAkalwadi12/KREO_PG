from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, require_admin, require_guest
from backend.models import GuestProfile, ReminderDispatch, RentInvoice, RentPlan, User
from backend.schemas import GenerateInvoicesRequest, InvoiceAdjustRequest, RentPlanCreate
from backend.services.rent_service import generate_monthly_invoices, run_rent_reminders_job
from backend.utils.helpers import log_activity

router = APIRouter(prefix="/api/rent", tags=["Rent Management"])


@router.get("/plans")
def list_rent_plans(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(RentPlan).order_by(RentPlan.id.desc()).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "room_type": p.room_type,
            "is_ac": p.is_ac,
            "monthly_amount": float(p.monthly_amount),
            "security_deposit_amount": float(p.security_deposit_amount),
            "late_fee_per_day": float(p.late_fee_per_day),
            "grace_days": p.grace_days,
            "due_day_of_month": p.due_day_of_month,
            "is_active": p.is_active,
        }
        for p in rows
    ]


@router.post("/plans", status_code=201)
def create_rent_plan(payload: RentPlanCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(RentPlan).filter(RentPlan.name == payload.name).first():
        raise HTTPException(status_code=400, detail="Rent plan with this name already exists.")
    plan = RentPlan(**payload.model_dump())
    db.add(plan)
    db.commit()
    return {"id": plan.id, "name": plan.name}


@router.get("/my-invoices")
def get_my_invoices(auth=Depends(require_guest), db: Session = Depends(get_db)):
    _, guest = auth
    rows = (
        db.query(RentInvoice)
        .filter(RentInvoice.guest_id == guest.id)
        .order_by(RentInvoice.billing_month.desc())
        .all()
    )
    return [
        {
            "id": i.id,
            "invoice_number": i.invoice_number,
            "billing_month": i.billing_month,
            "due_date": i.due_date.isoformat(),
            "base_rent": float(i.base_rent),
            "utility_charges": float(i.utility_charges),
            "late_fee": float(i.late_fee),
            "discount_amount": float(i.discount_amount),
            "adjustment_amount": float(i.adjustment_amount),
            "previous_balance": float(i.previous_balance),
            "total_amount": float(i.total_amount),
            "paid_amount": float(i.paid_amount),
            "balance_due": float(i.balance_due),
            "status": i.status,
            "notes": i.notes,
        }
        for i in rows
    ]


@router.get("/invoices")
def list_invoices(
    billing_month: Optional[str] = None,
    status_filter: Optional[str] = None,
    guest_code: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(RentInvoice, GuestProfile).join(GuestProfile, GuestProfile.id == RentInvoice.guest_id)
    if billing_month:
        q = q.filter(RentInvoice.billing_month == billing_month)
    if status_filter:
        q = q.filter(RentInvoice.status == status_filter)
    if guest_code:
        q = q.filter(GuestProfile.guest_code == guest_code.strip().upper())
    rows = q.order_by(RentInvoice.billing_month.desc(), RentInvoice.id.desc()).all()
    return [
        {
            "id": i.id,
            "invoice_number": i.invoice_number,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "billing_month": i.billing_month,
            "due_date": i.due_date.isoformat(),
            "base_rent": float(i.base_rent),
            "utility_charges": float(i.utility_charges),
            "late_fee": float(i.late_fee),
            "discount_amount": float(i.discount_amount),
            "adjustment_amount": float(i.adjustment_amount),
            "total_amount": float(i.total_amount),
            "paid_amount": float(i.paid_amount),
            "balance_due": float(i.balance_due),
            "status": i.status,
            "notes": i.notes,
        }
        for i, g in rows
    ]


@router.post("/invoices/generate")
def generate_invoices(
    payload: GenerateInvoicesRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = generate_monthly_invoices(
        db,
        billing_month=payload.billing_month,
        actor_user_id=admin.id,
        utility_charges=payload.utility_charges,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return res


@router.put("/invoices/{invoice_id}")
def adjust_invoice(
    invoice_id: int,
    payload: InvoiceAdjustRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    inv = db.query(RentInvoice).filter(RentInvoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    if payload.late_fee is not None:
        inv.late_fee = payload.late_fee
    if payload.discount_amount is not None:
        inv.discount_amount = payload.discount_amount
    if payload.adjustment_amount is not None:
        inv.adjustment_amount = payload.adjustment_amount
    if payload.utility_charges is not None:
        inv.utility_charges = payload.utility_charges
    if payload.due_date is not None:
        inv.due_date = payload.due_date
    if payload.notes is not None:
        inv.notes = payload.notes

    total = max(
        inv.base_rent + inv.utility_charges + inv.late_fee + inv.adjustment_amount - inv.discount_amount,
        Decimal("0.00"),
    )
    inv.total_amount = total
    inv.balance_due = max(total - inv.paid_amount, Decimal("0.00"))
    if inv.balance_due == Decimal("0.00"):
        inv.status = "Paid"
    elif inv.paid_amount > Decimal("0.00"):
        inv.status = "Partial"

    guest = db.query(GuestProfile).filter(GuestProfile.id == inv.guest_id).first()
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="INVOICE_ADJUSTED",
        module="Rent",
        record_id=inv.invoice_number,
        description=f"Adjusted invoice {inv.invoice_number}; new total INR {inv.total_amount:.2f}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Invoice updated", "total_amount": float(inv.total_amount), "balance_due": float(inv.balance_due)}


@router.post("/reminders/run")
def run_reminders_now(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    stats = run_rent_reminders_job(db, actor_user_id=admin.id)
    db.commit()
    return stats


@router.get("/reminders/history")
def reminder_history(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(ReminderDispatch, GuestProfile, RentInvoice)
        .join(GuestProfile, GuestProfile.id == ReminderDispatch.guest_id)
        .join(RentInvoice, RentInvoice.id == ReminderDispatch.invoice_id)
        .order_by(ReminderDispatch.dispatched_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": d.id,
            "invoice_number": inv.invoice_number,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "stage": d.reminder_stage,
            "channel": d.channel,
            "delivery_status": d.delivery_status,
            "error_detail": d.error_detail,
            "dispatched_at": d.dispatched_at.isoformat(),
        }
        for d, g, inv in rows
    ]
