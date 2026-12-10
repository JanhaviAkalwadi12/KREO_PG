from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import require_admin
from backend.models import Staff, StaffAttendance, StaffTask, User
from backend.schemas import StaffAttendanceCreate, StaffCreate, StaffTaskCreate
from backend.utils.helpers import generate_code

router = APIRouter(prefix="/api/staff", tags=["Staff Management"])


@router.get("")
def list_staff(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Staff).order_by(Staff.id.desc()).all()
    return [
        {
            "id": s.id,
            "staff_code": s.staff_code,
            "full_name": s.full_name,
            "designation": s.designation,
            "phone": s.phone,
            "email": s.email,
            "joining_date": s.joining_date.isoformat(),
            "monthly_salary": float(s.monthly_salary),
            "duty_schedule": s.duty_schedule,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@router.post("", status_code=201)
def create_staff(payload: StaffCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = Staff(staff_code=generate_code("STF")[:16], **payload.model_dump())
    db.add(s)
    db.commit()
    return {"id": s.id, "staff_code": s.staff_code}


@router.put("/{staff_id}/toggle")
def toggle_staff(staff_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = db.query(Staff).filter(Staff.id == staff_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Staff member not found.")
    s.is_active = not s.is_active
    db.commit()
    return {"is_active": s.is_active}


@router.get("/attendance")
def list_attendance(
    staff_id: Optional[int] = None,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(StaffAttendance, Staff).join(Staff, Staff.id == StaffAttendance.staff_id)
    if staff_id:
        q = q.filter(StaffAttendance.staff_id == staff_id)
    rows = q.order_by(StaffAttendance.attendance_date.desc()).limit(200).all()
    return [
        {
            "id": a.id,
            "staff_id": s.id,
            "staff_code": s.staff_code,
            "staff_name": s.full_name,
            "attendance_date": a.attendance_date.isoformat(),
            "status": a.status,
            "check_in_time": a.check_in_time,
            "check_out_time": a.check_out_time,
            "remarks": a.remarks,
        }
        for a, s in rows
    ]


@router.post("/attendance", status_code=201)
def mark_attendance(payload: StaffAttendanceCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    existing = (
        db.query(StaffAttendance)
        .filter(StaffAttendance.staff_id == payload.staff_id, StaffAttendance.attendance_date == payload.attendance_date)
        .first()
    )
    if existing:
        existing.status = payload.status
        existing.check_in_time = payload.check_in_time
        existing.check_out_time = payload.check_out_time
        existing.remarks = payload.remarks
    else:
        db.add(StaffAttendance(**payload.model_dump()))
    db.commit()
    return {"message": "Attendance recorded"}


@router.get("/tasks")
def list_tasks(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(StaffTask, Staff)
        .join(Staff, Staff.id == StaffTask.staff_id)
        .order_by(StaffTask.created_at.desc())
        .all()
    )
    return [
        {
            "id": t.id,
            "staff_id": s.id,
            "staff_name": s.full_name,
            "title": t.title,
            "description": t.description,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "priority": t.priority,
            "status": t.status,
        }
        for t, s in rows
    ]


@router.post("/tasks", status_code=201)
def create_task(payload: StaffTaskCreate, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.query(Staff).filter(Staff.id == payload.staff_id).first():
        raise HTTPException(status_code=404, detail="Staff member not found.")
    t = StaffTask(**payload.model_dump())
    db.add(t)
    db.commit()
    return {"id": t.id, "message": "Task assigned"}


@router.put("/tasks/{task_id}/status")
def update_task_status(task_id: int, status_val: str, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if status_val not in ("Pending", "In Progress", "Completed"):
        raise HTTPException(status_code=400, detail="Invalid task status.")
    t = db.query(StaffTask).filter(StaffTask.id == task_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Task not found.")
    t.status = status_val
    db.commit()
    return {"message": "Task updated"}
