from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

from backend.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(db_url: str) -> str:
    """Normalize PostgreSQL URLs to explicitly use psycopg2."""
    url = db_url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


def _build_engine():
    settings = get_settings()
    db_url = normalize_database_url(settings.DATABASE_URL)

    if db_url.startswith("sqlite"):
        engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    # Serverless-friendly PostgreSQL pooling (NullPool avoids stale sockets across Vercel cold starts)
    kwargs = {"pool_pre_ping": True}
    if settings.is_production:
        kwargs["poolclass"] = NullPool
    return create_engine(db_url, **kwargs)


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
