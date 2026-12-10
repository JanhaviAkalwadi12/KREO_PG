from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.dependencies import get_current_user, require_admin, require_guest
from backend.models import FoodFeedback, FoodMenu, GuestProfile, User
from backend.schemas import FoodFeedbackCreate, FoodMenuUpsert

router = APIRouter(prefix="/api/food", tags=["Food & Mess"])

DAYS_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MEAL_ORDER = ["Breakfast", "Lunch", "Evening Snacks", "Dinner"]


@router.get("/menu")
def get_weekly_menu(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(FoodMenu).all()
    day_idx = {d: i for i, d in enumerate(DAYS_ORDER)}
    meal_idx = {m: i for i, m in enumerate(MEAL_ORDER)}
    rows.sort(key=lambda r: (day_idx.get(r.day_of_week, 99), meal_idx.get(r.meal_type, 99)))
    return [
        {
            "id": r.id,
            "day_of_week": r.day_of_week,
            "meal_type": r.meal_type,
            "items": r.items,
            "timings": r.timings,
            "is_special": r.is_special,
            "updated_at": r.updated_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/menu")
def upsert_menu(
    payload: FoodMenuUpsert,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    row = (
        db.query(FoodMenu)
        .filter(FoodMenu.day_of_week == payload.day_of_week, FoodMenu.meal_type == payload.meal_type)
        .first()
    )
    if row:
        row.items = payload.items.strip()
        row.timings = payload.timings
        row.is_special = payload.is_special
    else:
        row = FoodMenu(**payload.model_dump())
        db.add(row)
    db.commit()
    return {"id": row.id, "message": "Menu saved"}


@router.get("/feedback")
def list_food_feedback(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(FoodFeedback, GuestProfile).join(GuestProfile, GuestProfile.id == FoodFeedback.guest_id)
    if user.role == "GUEST":
        guest = db.query(GuestProfile).filter(GuestProfile.user_id == user.id).first()
        if not guest:
            return []
        q = q.filter(FoodFeedback.guest_id == guest.id)
    rows = q.order_by(FoodFeedback.created_at.desc()).limit(100).all()
    return [
        {
            "id": f.id,
            "guest_code": g.guest_code,
            "guest_name": g.full_name,
            "meal_date": f.meal_date.isoformat(),
            "meal_type": f.meal_type,
            "rating": f.rating,
            "feedback_type": f.feedback_type,
            "comments": f.comments,
            "created_at": f.created_at.isoformat(),
        }
        for f, g in rows
    ]


@router.post("/feedback", status_code=201)
def submit_food_feedback(
    payload: FoodFeedbackCreate,
    auth=Depends(require_guest),
    db: Session = Depends(get_db),
):
    _, guest = auth
    fb = FoodFeedback(guest_id=guest.id, **payload.model_dump())
    db.add(fb)
    db.commit()
    return {"id": fb.id, "message": "Food feedback recorded"}
