"""Test settings are applied before the app is imported. Tests use SQLite and never touch Redis or the network."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="fnd-tests-")
os.environ.update(
    DATABASE_URL=f"sqlite:///{_tmp}/test.db",
    REDIS_ENABLED="false",
    RUN_JOBS_INLINE="true",
    AUTO_MIGRATE="false",
    BCRYPT_ROUNDS="4",
    WHOIS_ENABLED="false",
    MODEL_DIR=f"{_tmp}/artifacts",
    JWT_SECRET="test-secret-test-secret-test-secret-123",
    ADMIN_EMAIL="",
    ADMIN_PASSWORD="",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

ARTICLE = (
    "The city council voted on Tuesday to approve the budget for the next fiscal year, officials said. "
    "According to the transport department, the new rail line will open in March after safety inspections."
)
SENSATIONAL = (
    "SHOCKING!!! The government is secretly poisoning your water and the media is hiding the TRUTH from "
    "you! Share this before it gets BANNED, they are LYING to everyone!!!"
)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    limiter.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def make_user():
    """make_user("a@x.com", "factchecker") -> (user_id, auth headers)."""

    def _make(email: str = "user@example.com", role: str = "registered"):
        with SessionLocal() as db:
            u = User(email=email, password_hash=hash_password("password123"), role=role)
            db.add(u)
            db.commit()
            return u.id, {"Authorization": f"Bearer {create_access_token(u.id, role)}"}

    return _make


@pytest.fixture
def analyze(client):
    """analyze("text", ARTICLE, headers) -> final job JSON (jobs run inline in tests)."""

    def _go(input_type: str, content: str, headers: dict | None = None):
        r = client.post("/analyze", json={"input_type": input_type, "content": content}, headers=headers or {})
        assert r.status_code == 202, r.text
        return client.get(f"/analyze/{r.json()['job_id']}", headers=headers or {}).json()

    return _go
