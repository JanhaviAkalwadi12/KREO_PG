from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_client_ip, require_admin
from backend.models import (
    Bed,
    Building,
    CheckinRecord,
    CheckoutRecord,
    Floor,
    GuestProfile,
    Room,
    RoomAllocation,
    SecurityDeposit,
    User,
)
from backend.schemas import (
    AllocateBedRequest,
    BedCreate,
    BedUpdate,
    BuildingCreate,
    CheckinCreate,
    CheckoutProcessRequest,
    FloorCreate,
    RoomCreate,
    RoomUpdate,
)
from backend.services.notification_service import notify_user
from backend.utils.helpers import generate_code, log_activity

router = APIRouter(prefix="/api/rooms", tags=["Rooms & Beds"])


@router.get("/buildings")
def list_buildings(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Building).order_by(Building.id.asc()).all()
    return [
        {
            "id": b.id,
            "name": b.name,
            "code": b.code,
            "address": b.address,
            "gender_policy": b.gender_policy,
            "is_active": b.is_active,
        }
        for b in rows
    ]


@router.post("/buildings", status_code=201)
def create_building(
    payload: BuildingCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(Building).filter((Building.name == payload.name) | (Building.code == payload.code)).first():
        raise HTTPException(status_code=400, detail="Building name or code already exists.")
    b = Building(**payload.model_dump())
    db.add(b)
    db.flush()
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        action="BUILDING_CREATED",
        module="Rooms",
        record_id=str(b.id),
        description=f"Created building {b.name} ({b.code}).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": b.id, "name": b.name, "code": b.code}


@router.get("/floors")
def list_floors(
    building_id: Optional[int] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Floor)
    if building_id:
        q = q.filter(Floor.building_id == building_id)
    rows = q.order_by(Floor.building_id, Floor.floor_number).all()
    return [{"id": f.id, "building_id": f.building_id, "floor_number": f.floor_number, "label": f.label} for f in rows]


@router.post("/floors", status_code=201)
def create_floor(
    payload: FloorCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not db.query(Building).filter(Building.id == payload.building_id).first():
        raise HTTPException(status_code=404, detail="Building not found.")
    if db.query(Floor).filter(Floor.building_id == payload.building_id, Floor.floor_number == payload.floor_number).first():
        raise HTTPException(status_code=400, detail="Floor already exists in this building.")
    f = Floor(**payload.model_dump())
    db.add(f)
    db.commit()
    return {"id": f.id, "label": f.label}


@router.get("")
def list_rooms_with_beds(
    building_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Room)
    if building_id:
        q = q.filter(Room.building_id == building_id)
    if status_filter:
        q = q.filter(Room.status == status_filter)
    rooms = q.order_by(Room.room_number.asc()).all()

    out = []
    for r in rooms:
        bldg = db.query(Building).filter(Building.id == r.building_id).first()
        flr = db.query(Floor).filter(Floor.id == r.floor_id).first()
        beds = db.query(Bed).filter(Bed.room_id == r.id).order_by(Bed.bed_label.asc()).all()
        bed_list = []
        for bd in beds:
            guest_name = None
            guest_code = None
            if bd.current_guest_id:
                gp = db.query(GuestProfile).filter(GuestProfile.id == bd.current_guest_id).first()
                if gp:
                    guest_name = gp.full_name
                    guest_code = gp.guest_code
            bed_list.append({
                "id": bd.id,
                "bed_label": bd.bed_label,
                "monthly_rent": float(bd.monthly_rent),
                "status": bd.status,
                "current_guest_id": bd.current_guest_id,
                "guest_code": guest_code,
                "guest_name": guest_name,
            })
        occupied_count = sum(1 for b in beds if b.status == "Occupied")
        out.append({
            "id": r.id,
            "building_id": r.building_id,
            "building_name": bldg.name if bldg else None,
            "floor_id": r.floor_id,
            "floor_label": flr.label if flr else None,
            "room_number": r.room_number,
            "room_type": r.room_type,
            "capacity": r.capacity,
            "occupied_beds": occupied_count,
            "vacant_beds": max(len(beds) - occupied_count, 0),
            "is_ac": r.is_ac,
            "bathroom_type": r.bathroom_type,
            "base_rent": float(r.base_rent),
            "status": r.status,
            "amenities": r.amenities,
            "beds": bed_list,
        })
    return out


@router.post("", status_code=201)
def create_room(
    payload: RoomCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    flr = db.query(Floor).filter(Floor.id == payload.floor_id, Floor.building_id == payload.building_id).first()
    if not flr:
        raise HTTPException(status_code=404, detail="Building/floor combination not found.")
    if db.query(Room).filter(Room.floor_id == payload.floor_id, Room.room_number == payload.room_number).first():
        raise HTTPException(status_code=400, detail="Room number already exists on this floor.")

    data = payload.model_dump(exclude={"auto_create_beds"})
    room = Room(**data)
    db.add(room)
    db.flush()

    if payload.auto_create_beds:
        labels = ["A", "B", "C", "D", "E", "F"]
        for i in range(payload.capacity):
            db.add(
                Bed(
                    room_id=room.id,
                    bed_label=labels[i],
                    monthly_rent=payload.base_rent,
                    status="Under Maintenance" if payload.status == "Under Maintenance" else "Available",
                )
            )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        action="ROOM_CREATED",
        module="Rooms",
        record_id=room.room_number,
        description=f"Created room {room.room_number} ({room.room_type}, cap {room.capacity}).",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": room.id, "room_number": room.room_number}


@router.put("/{room_id}")
def update_room(
    room_id: int,
    payload: RoomUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    room = db.query(Room).filter(Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(room, k, v)
    db.commit()
    return {"message": "Room updated"}


@router.post("/beds", status_code=201)
def add_bed(payload: BedCreate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    room = db.query(Room).filter(Room.id == payload.room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Room not found.")
    existing_beds = db.query(Bed).filter(Bed.room_id == room.id).count()
    if existing_beds >= room.capacity:
        raise HTTPException(status_code=400, detail=f"Room capacity ({room.capacity}) reached. Cannot add more beds.")
    bed = Bed(**payload.model_dump())
    db.add(bed)
    db.commit()
    return {"id": bed.id, "bed_label": bed.bed_label}


@router.put("/beds/{bed_id}")
def update_bed(bed_id: int, payload: BedUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    bed = db.query(Bed).filter(Bed.id == bed_id).first()
    if not bed:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if payload.status and bed.current_guest_id and payload.status != "Occupied":
        raise HTTPException(status_code=400, detail="Deallocate or check out current guest before changing bed status.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(bed, k, v)
    db.commit()
    return {"message": "Bed updated"}


def _sync_room_occupancy_status(db: Session, room: Room) -> None:
    if room.status == "Under Maintenance":
        return
    beds = db.query(Bed).filter(Bed.room_id == room.id).all()
    if beds and all(b.status == "Occupied" for b in beds):
        room.status = "Occupied"
    elif any(b.status == "Reserved" for b in beds) and not any(b.status == "Available" for b in beds):
        room.status = "Reserved"
    else:
        room.status = "Available"


@router.post("/allocate")
def allocate_bed(
    payload: AllocateBedRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    guest = db.query(GuestProfile).filter(GuestProfile.id == payload.guest_id).first()
    if not guest:
        raise HTTPException(status_code=404, detail="Guest not found.")
    if guest.status in ("Rejected", "Checked Out", "Inactive"):
        raise HTTPException(status_code=400, detail=f"Cannot allocate bed to guest in status '{guest.status}'.")

    bed = db.query(Bed).filter(Bed.id == payload.bed_id).with_for_update().first()
    if not bed:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if bed.status != "Available" or bed.current_guest_id is not None:
        raise HTTPException(status_code=409, detail="Selected bed is not available (already occupied, reserved, or under maintenance).")

    room = db.query(Room).filter(Room.id == bed.room_id).with_for_update().first()
    if room.status == "Under Maintenance":
        raise HTTPException(status_code=409, detail="Room is currently under maintenance.")

    # Guard against exceeding room capacity
    occupied_in_room = db.query(Bed).filter(Bed.room_id == room.id, Bed.status == "Occupied").count()
    if occupied_in_room >= room.capacity:
        raise HTTPException(status_code=409, detail="Room capacity is already full.")

    # Close any prior active allocation for this guest (room change)
    prior_alloc = (
        db.query(RoomAllocation)
        .filter(RoomAllocation.guest_id == guest.id, RoomAllocation.is_active.is_(True))
        .first()
    )
    if prior_alloc:
        prior_alloc.is_active = False
        prior_alloc.end_date = payload.start_date
        old_bed = db.query(Bed).filter(Bed.id == prior_alloc.bed_id).with_for_update().first()
        if old_bed:
            old_bed.status = "Available"
            old_bed.current_guest_id = None
            old_room = db.query(Room).filter(Room.id == old_bed.room_id).first()
            if old_room:
                _sync_room_occupancy_status(db, old_room)

    agreed = payload.agreed_rent if payload.agreed_rent is not None else bed.monthly_rent
    alloc = RoomAllocation(
        guest_id=guest.id,
        room_id=room.id,
        bed_id=bed.id,
        agreed_rent=agreed,
        start_date=payload.start_date,
        is_active=True,
        allocated_by=admin.id,
        notes=payload.notes,
    )
    db.add(alloc)

    bed.status = "Occupied"
    bed.current_guest_id = guest.id
    _sync_room_occupancy_status(db, room)

    if guest.status in ("Registration Pending", "Under Verification", "Approved"):
        guest.status = "Active Tenant"
    if not guest.actual_joining_date:
        guest.actual_joining_date = payload.start_date

    notify_user(
        db,
        user_id=guest.user_id,
        title="Room & Bed Allocated",
        message=f"You have been allocated Room {room.room_number}, Bed {bed.bed_label} (Rent: INR {agreed:,.2f}/month).",
        category="Room",
        link_url="/guest/my-room.html",
    )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code,
        action="BED_ALLOCATED",
        module="Rooms",
        record_id=f"{room.room_number}-{bed.bed_label}",
        description=f"Allocated Room {room.room_number} Bed {bed.bed_label} to {guest.guest_code}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Bed allocated successfully", "allocation_id": alloc.id}


@router.post("/checkin", status_code=201)
def process_checkin(
    payload: CheckinCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    alloc_res = allocate_bed(
        AllocateBedRequest(
            guest_id=payload.guest_id,
            bed_id=payload.bed_id,
            start_date=payload.checkin_date,
            agreed_rent=payload.agreed_rent,
            notes=payload.remarks,
        ),
        request=request,
        admin=admin,
        db=db,
    )
    guest = db.query(GuestProfile).filter(GuestProfile.id == payload.guest_id).first()
    checkin = CheckinRecord(
        guest_id=payload.guest_id,
        room_id=payload.room_id,
        bed_id=payload.bed_id,
        checkin_date=payload.checkin_date,
        documents_verified=payload.documents_verified,
        agreed_rent=payload.agreed_rent,
        deposit_collected=payload.deposit_collected,
        processed_by=admin.id,
        remarks=payload.remarks,
    )
    db.add(checkin)

    if payload.deposit_collected > Decimal("0.00"):
        db.add(
            SecurityDeposit(
                deposit_code=generate_code("DEP"),
                guest_id=payload.guest_id,
                amount_collected=payload.deposit_collected,
                collected_date=payload.checkin_date,
                payment_mode=payload.deposit_mode,
                payment_reference=payload.deposit_reference,
                status="Held",
            )
        )

    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="GUEST_CHECKED_IN",
        module="Checkin",
        record_id=str(checkin.id),
        description=f"Completed check-in for {guest.guest_code if guest else payload.guest_id}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Check-in completed", "allocation_id": alloc_res["allocation_id"]}


@router.get("/checkouts")
def list_checkouts(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(CheckoutRecord, GuestProfile)
        .join(GuestProfile, GuestProfile.id == CheckoutRecord.guest_id)
        .order_by(CheckoutRecord.created_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "guest_id": g.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "requested_date": c.requested_date.isoformat(),
            "planned_checkout_date": c.planned_checkout_date.isoformat(),
            "actual_checkout_date": c.actual_checkout_date.isoformat() if c.actual_checkout_date else None,
            "notice_period_met": c.notice_period_met,
            "room_condition": c.room_condition,
            "outstanding_rent": float(c.outstanding_rent),
            "deductions": float(c.deductions),
            "deposit_refund_amount": float(c.deposit_refund_amount),
            "status": c.status,
            "settlement_notes": c.settlement_notes,
        }
        for c, g in rows
    ]


@router.post("/checkouts/{checkout_id}/process")
def process_checkout(
    checkout_id: int,
    payload: CheckoutProcessRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rec = db.query(CheckoutRecord).filter(CheckoutRecord.id == checkout_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Checkout record not found.")
    guest = db.query(GuestProfile).filter(GuestProfile.id == rec.guest_id).first()

    rec.status = payload.status
    rec.actual_checkout_date = payload.actual_checkout_date or date.today()
    rec.notice_period_met = payload.notice_period_met
    rec.room_condition = payload.room_condition
    rec.outstanding_rent = payload.outstanding_rent
    rec.deductions = payload.deductions
    rec.deposit_refund_amount = payload.deposit_refund_amount
    rec.settlement_notes = payload.settlement_notes
    rec.processed_by = admin.id

    # Mark room/bed available ONLY after checkout completion
    if payload.status == "Completed":
        alloc = (
            db.query(RoomAllocation)
            .filter(RoomAllocation.guest_id == rec.guest_id, RoomAllocation.is_active.is_(True))
            .first()
        )
        if alloc:
            alloc.is_active = False
            alloc.end_date = rec.actual_checkout_date
            bed = db.query(Bed).filter(Bed.id == alloc.bed_id).with_for_update().first()
            if bed:
                bed.status = "Available"
                bed.current_guest_id = None
                room = db.query(Room).filter(Room.id == bed.room_id).first()
                if room:
                    _sync_room_occupancy_status(db, room)
        if guest:
            guest.status = "Checked Out"

    if guest:
        notify_user(
            db,
            user_id=guest.user_id,
            title=f"Checkout Update: {payload.status}",
            message=f"Your checkout status is '{payload.status}'. Refund calculated: INR {payload.deposit_refund_amount:,.2f}.",
            category="Checkout",
            link_url="/guest/deposit.html",
        )
    log_activity(
        db,
        user_id=admin.id,
        role="ADMIN",
        guest_code=guest.guest_code if guest else None,
        action="CHECKOUT_PROCESSED",
        module="Checkout",
        record_id=str(rec.id),
        description=f"Checkout {rec.id} updated to {payload.status}.",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Checkout {payload.status}"}
