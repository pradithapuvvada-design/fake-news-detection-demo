"""The app must work without Redis/Celery and without Postgres (plain `uvicorn app.main:app`)."""
import pytest

from app.core.config import get_settings
from tests.conftest import ARTICLE


@pytest.fixture
def celery_mode(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "run_jobs_inline", False)
    monkeypatch.setattr(s, "redis_enabled", True)
    monkeypatch.setattr("app.core.rate_limit.limiter.redis_ok", lambda: True)  # pretend Redis answered
    return s


def test_job_runs_in_process_when_celery_is_unreachable(client, celery_mode, monkeypatch):
    from app.workers import tasks

    def broker_down(*_a, **_k):
        raise ConnectionError("Error 111 connecting to localhost:6379. Connection refused.")

    monkeypatch.setattr(tasks.analyze_content, "delay", broker_down)
    r = client.post("/analyze", json={"input_type": "text", "content": ARTICLE})
    assert r.status_code == 202
    job = client.get(f"/analyze/{r.json()['job_id']}").json()
    assert job["status"] == "done" and job["result"]["score"] is not None


def test_no_redis_means_in_process_jobs_without_touching_celery(client, celery_mode, monkeypatch):
    from app.workers import tasks

    monkeypatch.setattr("app.core.rate_limit.limiter.redis_ok", lambda: False)
    monkeypatch.setattr(tasks.analyze_content, "delay", lambda *_: pytest.fail("Celery must not be used"))
    r = client.post("/analyze", json={"input_type": "text", "content": ARTICLE})
    assert client.get(f"/analyze/{r.json()['job_id']}").json()["status"] == "done"


def test_celery_is_used_when_available(client, celery_mode, monkeypatch):
    from app.workers import tasks

    sent = []
    monkeypatch.setattr(tasks.analyze_content, "delay", lambda job_id: sent.append(job_id))
    r = client.post("/analyze", json={"input_type": "text", "content": ARTICLE})
    assert r.status_code == 202 and sent == [r.json()["job_id"]]
    assert client.get(f"/analyze/{r.json()['job_id']}").json()["status"] == "queued"


def test_migrations_create_the_schema_on_an_empty_database():
    """What a fresh clone does: empty database -> upgrade_to_head() -> usable tables."""
    import sqlite3

    import app.db.migrate as migrate
    from app.db.session import Base, engine

    Base.metadata.drop_all(engine)  # start from an empty file, as on a fresh clone
    migrate.upgrade_to_head()
    tables = {r[0] for r in sqlite3.connect(engine.url.database).execute("select name from sqlite_master")}
    assert {"users", "analysis_requests", "analysis_results", "alembic_version"} <= tables
