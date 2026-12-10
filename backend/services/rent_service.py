import calendar
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.models import (
    Bed,
    GuestProfile,
    ReminderDispatch,
    RentInvoice,
    RoomAllocation,
)
from backend.services.email_service import send_email
from backend.services.notification_service import get_or_create_preferences, notify_all_admins, notify_user
from backend.services.sms_service import send_sms_message
from backend.services.whatsapp_service import send_whatsapp_message
from backend.utils.helpers import generate_code, get_system_setting, log_activity


def _safe_due_date(billing_month: str, due_day: int) -> date:
    year, month = map(int, billing_month.split("-"))
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(max(due_day, 1), max_day))


def generate_monthly_invoices(
    db: Session,
    *,
    billing_month: str,
    actor_user_id: Optional[int],
    utility_charges: Decimal = Decimal("0.00"),
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate monthly rent invoices for active/notice-period tenants without duplicates."""
    default_due_day = int(get_system_setting(db, "default_rent_due_day", "5") or "5")
    eligible_guests = (
        db.query(GuestProfile)
        .filter(GuestProfile.status.in_(["Active Tenant", "Notice Period"]))
        .all()
    )

    created_count = 0
    skipped_count = 0
    created_invoices: List[str] = []

    for guest in eligible_guests:
        existing = (
            db.query(RentInvoice)
            .filter(RentInvoice.guest_id == guest.id, RentInvoice.billing_month == billing_month)
            .first()
        )
        if existing:
            skipped_count += 1
            continue

        alloc = (
            db.query(RoomAllocation)
            .filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True))
            .first()
        )
        base_rent = guest.monthly_rent_override
        if base_rent is None and alloc:
            base_rent = alloc.agreed_rent
        if base_rent is None and alloc:
            bed = db.query(Bed).filter(Bed.id == alloc.bed_id).first()
            if bed:
                base_rent = bed.monthly_rent
        if base_rent is None or base_rent <= Decimal("0.00"):
            skipped_count += 1
            continue

        # Sum previous unpaid balance on earlier open invoices for display reference
        prev_open = (
            db.query(RentInvoice)
            .filter(
                RentInvoice.guest_id == guest.id,
                RentInvoice.billing_month < billing_month,
                RentInvoice.status.in_(["Pending", "Partial", "Overdue"]),
            )
            .all()
        )
        prev_bal = sum((inv.balance_due for inv in prev_open), Decimal("0.00"))

        due_day = guest.rent_due_day or default_due_day
        due_dt = _safe_due_date(billing_month, due_day)
        total = base_rent + utility_charges

        inv = RentInvoice(
            invoice_number=generate_code("INV"),
            guest_id=guest.id,
            allocation_id=alloc.id if alloc else None,
            billing_month=billing_month,
            due_date=due_dt,
            base_rent=base_rent,
            utility_charges=utility_charges,
            late_fee=Decimal("0.00"),
            discount_amount=Decimal("0.00"),
            adjustment_amount=Decimal("0.00"),
            previous_balance=prev_bal,
            total_amount=total,
            paid_amount=Decimal("0.00"),
            balance_due=total,
            status="Pending",
        )
        db.add(inv)
        db.flush()
        created_count += 1
        created_invoices.append(inv.invoice_number)

        notify_user(
            db,
            user_id=guest.user_id,
            title=f"Rent Invoice Generated ({billing_month})",
            message=f"Invoice {inv.invoice_number} for INR {inv.total_amount:,.2f} is due on {inv.due_date.isoformat()}.",
            category="Rent",
            link_url="/guest/my-rent.html",
        )

    log_activity(
        db,
        user_id=actor_user_id,
        role="ADMIN" if actor_user_id else "SYSTEM",
        action="MONTHLY_INVOICES_GENERATED",
        module="Rent",
        record_id=billing_month,
        description=f"Generated {created_count} invoices for {billing_month} (skipped {skipped_count}).",
        ip_address=ip_address,
    )
    return {
        "billing_month": billing_month,
        "created_count": created_count,
        "skipped_count": skipped_count,
        "invoice_numbers": created_invoices,
    }


def _dispatch_once(
    db: Session,
    *,
    invoice: RentInvoice,
    guest: GuestProfile,
    stage: str,
    channel: str,
    title: str,
    message: str,
) -> Optional[str]:
    exists = (
        db.query(ReminderDispatch)
        .filter(
            ReminderDispatch.invoice_id == invoice.id,
            ReminderDispatch.reminder_stage == stage,
            ReminderDispatch.channel == channel,
        )
        .first()
    )
    if exists:
        return None

    status = "Skipped_Unconfigured"
    detail = ""
    provider_id = None

    if channel == "in_app":
        notify_user(
            db,
            user_id=guest.user_id,
            title=title,
            message=message,
            category="Rent",
            link_url="/guest/my-rent.html",
        )
        status = "Sent"
        detail = "Delivered to in-app notification inbox."
    elif channel == "email":
        res = send_email(guest.email, title, message)
        status = res["status"]
        detail = res["detail"]
    elif channel == "whatsapp":
        res = send_whatsapp_message(guest.mobile, f"{title}\n{message}")
        status = res["status"]
        detail = res["detail"]
        provider_id = res.get("provider_message_id")
    elif channel == "sms":
        res = send_sms_message(guest.mobile, f"{title}: {message}")
        status = res["status"]
        detail = res["detail"]

    db.add(
        ReminderDispatch(
            invoice_id=invoice.id,
            guest_id=guest.id,
            reminder_stage=stage,
            channel=channel,
            delivery_status=status,
            provider_message_id=provider_id,
            error_detail=None if status == "Sent" else detail,
        )
    )
    return status


def run_rent_reminders_job(
    db: Session,
    *,
    as_of_date: Optional[date] = None,
    actor_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate pending/partial/overdue invoices, apply late fees past grace days, and dispatch reminders without duplicates."""
    today = as_of_date or date.today()
    grace_days = int(get_system_setting(db, "default_grace_days", "3") or "3")
    late_fee_per_day = Decimal(get_system_setting(db, "default_late_fee_per_day", "50.00") or "50.00")
    days_csv = get_system_setting(db, "reminder_days_before_csv", "5,2,0") or "5,2,0"
    configured_days = {int(x.strip()) for x in days_csv.split(",") if x.strip().lstrip("-").isdigit()}

    open_invoices = (
        db.query(RentInvoice)
        .filter(RentInvoice.status.in_(["Pending", "Partial", "Overdue"]), RentInvoice.balance_due > 0)
        .all()
    )

    stats = {"processed": 0, "marked_overdue": 0, "reminders_sent": 0, "skipped_unconfigured": 0}

    for inv in open_invoices:
        stats["processed"] += 1
        guest = db.query(GuestProfile).filter(GuestProfile.id == inv.guest_id).first()
        if not guest:
            continue

        days_until_due = (inv.due_date - today).days
        stage: Optional[str] = None
        title = ""
        msg = ""

        if days_until_due < 0:
            overdue_days = abs(days_until_due)
            if inv.status != "Overdue":
                inv.status = "Overdue"
                stats["marked_overdue"] += 1
            if overdue_days > grace_days and late_fee_per_day > 0:
                billable_days = overdue_days - grace_days
                target_late_fee = late_fee_per_day * Decimal(billable_days)
                if target_late_fee > inv.late_fee:
                    delta = target_late_fee - inv.late_fee
                    inv.late_fee = target_late_fee
                    inv.total_amount += delta
                    inv.balance_due += delta
            stage = "OVERDUE"
            title = f"Rent Overdue Notice ({inv.billing_month})"
            msg = f"Dear {guest.full_name} ({guest.guest_code}), invoice {inv.invoice_number} of INR {inv.balance_due:,.2f} was due on {inv.due_date.isoformat()}. Please settle immediately."
        elif days_until_due == 0 and 0 in configured_days:
            stage = "DUE_TODAY"
            title = f"Rent Due Today ({inv.billing_month})"
            msg = f"Dear {guest.full_name} ({guest.guest_code}), your rent invoice {inv.invoice_number} of INR {inv.balance_due:,.2f} is due today ({inv.due_date.isoformat()})."
        elif days_until_due in configured_days and days_until_due > 0:
            stage = f"T_MINUS_{days_until_due}"
            title = f"Rent Due in {days_until_due} Days ({inv.billing_month})"
            msg = f"Reminder for {guest.full_name} ({guest.guest_code}): rent invoice {inv.invoice_number} of INR {inv.balance_due:,.2f} is due on {inv.due_date.isoformat()}."

        if not stage:
            continue

        prefs = get_or_create_preferences(db, guest.user_id)
        channels: List[str] = []
        if prefs.in_app_enabled:
            channels.append("in_app")
        if prefs.email_enabled:
            channels.append("email")
        if prefs.whatsapp_enabled:
            channels.append("whatsapp")
        if prefs.sms_enabled:
            channels.append("sms")

        for ch in channels:
            res_status = _dispatch_once(
                db,
                invoice=inv,
                guest=guest,
                stage=stage,
                channel=ch,
                title=title,
                message=msg,
            )
            if res_status == "Sent":
                stats["reminders_sent"] += 1
            elif res_status == "Skipped_Unconfigured":
                stats["skipped_unconfigured"] += 1

        if stage == "OVERDUE":
            notify_all_admins(
                db,
                title=f"Overdue Rent: {guest.guest_code}",
                message=f"{guest.full_name} ({guest.guest_code}) has overdue rent INR {inv.balance_due:,.2f} (Invoice {inv.invoice_number}).",
                category="Rent",
                link_url="/admin/rent.html",
            )

    log_activity(
        db,
        user_id=actor_user_id,
        role="ADMIN" if actor_user_id else "SYSTEM",
        action="RENT_REMINDERS_RUN",
        module="Rent",
        description=f"Processed {stats['processed']} invoices: {stats['reminders_sent']} reminders sent, {stats['marked_overdue']} marked overdue.",
    )
    return stats
