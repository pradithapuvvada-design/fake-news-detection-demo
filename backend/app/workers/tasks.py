from app.db.session import SessionLocal
from app.services import jobs
from app.workers.celery_app import celery_app


@celery_app.task(name="analyze_content")
def analyze_content(job_id: str) -> None:
    """Runs one analysis job (FR-015). Status moves queued -> scraping -> analyzing -> explaining -> done."""
    with SessionLocal() as db:
        jobs.run_job(db, job_id)


@celery_app.task(name="cleanup_guest_data")
def cleanup_guest_data() -> int:
    """Deletes guest analyses past the retention window (NFR-PR-01)."""
    with SessionLocal() as db:
        return jobs.cleanup_guest_data(db)
