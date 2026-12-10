import os
from pathlib import Path
import sys
import tempfile

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Configure test environment before importing app
_tmp_dir = tempfile.mkdtemp(prefix="pgms_test_")
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["LOCAL_UPLOAD_DIR"] = os.path.join(_tmp_dir, "uploads")
os.environ["ENVIRONMENT"] = "test"
os.environ["SERVE_STATIC_FRONTEND"] = "false"
os.environ["ADMIN_AUTO_BOOTSTRAP"] = "true"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-with-sufficient-length-0123456789abcdef"

from backend.config import get_settings  # noqa: E402
from backend.database import Base, get_db  # noqa: E402
from backend.init_db import ensure_initial_admin  # noqa: E402
from backend.main import app  # noqa: E402

get_settings.cache_clear()

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


@event.listens_for(TEST_ENGINE, "connect")
def _fk_pragma(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()
    ensure_initial_admin(db, force_create=True)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login_with_csrf(client: TestClient, identifier: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("csrf_token")
    if csrf:
        client.headers.update({"X-CSRF-Token": csrf})
    return resp.json()
