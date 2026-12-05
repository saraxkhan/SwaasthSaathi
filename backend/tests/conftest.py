"""Pytest fixtures for backend API and core tests."""
import sys
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.config import get_settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import create_app  # noqa: E402

from app import database  # noqa: E402


@pytest.fixture
def isolated_db(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        db_file = tmp_path / "test_api.db"
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setenv("ENV", "test")
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
        monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
        get_settings.cache_clear()

        eng = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
        Base.metadata.create_all(bind=eng)
        old_session_local = database.SessionLocal
        database.SessionLocal = TestingSession
        from app.api import scans as scans_api

        scans_api.SessionLocal = TestingSession

        def override_get_db():
            db = TestingSession()
            try:
                yield db
            finally:
                db.close()

        from app.auth.security import limiter

        limiter.reset()
        app = create_app()
        app.dependency_overrides[get_db] = override_get_db
        yield app, TestingSession, upload_dir

        database.SessionLocal = old_session_local
        scans_api.SessionLocal = old_session_local
        eng.dispose()
        get_settings.cache_clear()


@pytest_asyncio.fixture
async def client(isolated_db) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Authenticated client with a signed-up test user (cookies + CSRF header)."""
    app, _session_cls, _upload_dir = isolated_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        r = await ac.post(
            "/api/v1/auth/signup",
            json={
                "email": "owner@example.com",
                "password": "StrongPassword123!",
                "full_name": "Test Owner",
                "consent_accepted": True,
            },
        )
        assert r.status_code == 201
        csrf = r.json()["csrf_token"]
        ac.headers["X-CSRF-Token"] = csrf
        yield ac


@pytest_asyncio.fixture
async def anon_client(isolated_db) -> AsyncGenerator[httpx.AsyncClient, None]:
    app, _session_cls, _upload_dir = isolated_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
