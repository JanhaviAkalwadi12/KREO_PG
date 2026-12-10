from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import get_settings
from backend.database import Base, SessionLocal, engine
from backend.init_db import ensure_initial_admin
from backend.routes import (
    admin,
    auth,
    complaints,
    documents,
    expenses,
    food,
    guests,
    notifications,
    payments,
    receipts,
    rent,
    reports,
    rooms,
    staff,
    visitors,
)

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure tables and initial admin exist on local dev startup (skipped in test harness)
    if settings.ENVIRONMENT != "test" and (settings.DATABASE_URL.startswith("sqlite") or settings.ADMIN_AUTO_BOOTSTRAP):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            ensure_initial_admin(db, force_create=False)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "pgms-api", "environment": settings.ENVIRONMENT}


# Register modular routers
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(guests.router)
app.include_router(rooms.router)
app.include_router(rent.router)
app.include_router(payments.router)
app.include_router(receipts.router)
app.include_router(complaints.router)
app.include_router(food.router)
app.include_router(visitors.router)
app.include_router(staff.router)
app.include_router(expenses.router)
app.include_router(documents.router)
app.include_router(notifications.router)
app.include_router(reports.router)

# Local development static frontend serving (Vercel serves frontend/ directly via vercel.json rewrites)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if settings.SERVE_STATIC_FRONTEND and FRONTEND_DIR.exists():
    @app.get("/")
    def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")

    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
