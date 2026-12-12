from collections.abc import Generator

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

database_url = make_url(settings.DATABASE_URL)
connect_args = {}
if database_url.drivername.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    if database_url.database and database_url.database != ":memory:":
        database_path = Path(database_url.database)
        if not database_path.is_absolute():
            database_path = (Path(__file__).resolve().parents[3] / database_path).resolve()
        database_path.parent.mkdir(parents=True, exist_ok=True)
        database_url = database_url.set(database=str(database_path))

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    future=True,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> bool:
    """Verify live database connectivity with a lightweight SELECT 1 probe."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
