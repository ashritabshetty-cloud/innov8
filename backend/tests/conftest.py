import os
import sys
from pathlib import Path

os.environ.setdefault("GREENSCHED_SKIP_STARTUP_SEED", "1")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.api.deps import get_db  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.seed import ensure_seed_data  # noqa: E402
from app.main import create_app  # noqa: E402
from scripts.generate_baseline_data import RAW_CSV_PATH, save_baseline_datasets  # noqa: E402


@pytest.fixture(scope="session")
def test_engine():
    if not RAW_CSV_PATH.exists():
        save_baseline_datasets(days=60)

    db_url = os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    pool_kwargs = {"poolclass": StaticPool} if db_url.startswith("sqlite") else {}

    engine = create_engine(db_url, connect_args=connect_args, **pool_kwargs)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as session:
        ensure_seed_data(session)

    yield engine, TestingSessionLocal
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session(test_engine):
    _, TestingSessionLocal = test_engine
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_engine):
    _, TestingSessionLocal = test_engine
    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
