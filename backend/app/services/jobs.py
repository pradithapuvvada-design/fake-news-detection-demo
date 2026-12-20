"""Analysis jobs stored in PostgreSQL (AnalysisRequests / AnalysisResults). Replaces the old in-memory store."""
import hashlib
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.pipeline import PipelineError, run_pipeline
from app.models import AnalysisRequest, AnalysisResultRow
from app.schemas.analysis import (
    AnalysisResult,
    AnalyzeRequest,
    InputType,
    JobResponse,
    JobStatus,
    Verdict,
)

log = logging.getLogger(__name__)


def content_hash(input_type: str, content: str) -> str:
    return hashlib.sha256(f"{input_type}\n{content.strip()}".encode()).hexdigest()


def create_request(db: Session, req: AnalyzeRequest, user_id: str | None) -> AnalysisRequest:
    row = AnalysisRequest(
        user_id=user_id,
        input_type=req.input_type.value,
        content=req.content,
        url=req.content if req.input_type == InputType.url else None,
        domain=(urlparse(req.content).hostname if req.input_type == InputType.url else None),
        content_hash=content_hash(req.input_type.value, req.content),
        status=JobStatus.queued.value,
    )
    db.add(row)
    db.commit()
    return row


def _store_result(db: Session, row: AnalysisRequest, result: AnalysisResult, cached: bool = False) -> None:
    result.cached = cached
    payload = result.model_dump(mode="json")
    existing = db.execute(
        select(AnalysisResultRow).where(AnalysisResultRow.request_id == row.id)
    ).scalars().first()
    values = dict(
        verdict=result.verdict.value,
        final_score=result.score,
        roberta_score=result.components.roberta,
        stylometric_score=result.components.stylometric,
        domain_score=result.components.domain,
        sensationalism=result.indicators.sensationalism,
        clickbait_flag=result.indicators.clickbait,
        sentiment=result.indicators.sentiment,
        shap_json=payload["shap_tokens"],
        result_json=payload,
        model_version=result.model_version,
        original_verdict=result.original_verdict.value if result.original_verdict else None,
        overridden=result.verified_by_fact_checker,
        cached=cached,
    )
    if existing is None:
        db.add(AnalysisResultRow(request_id=row.id, **values))
    else:
        for k, v in values.items():
            setattr(existing, k, v)
    db.commit()


def _find_cached(db: Session, row: AnalysisRequest) -> AnalysisResultRow | None:
    s = get_settings()
    cutoff = datetime.now(UTC) - timedelta(hours=s.cache_ttl_hours)
    q = (
        select(AnalysisResultRow)
        .join(AnalysisRequest, AnalysisRequest.id == AnalysisResultRow.request_id)
        .where(
            AnalysisRequest.content_hash == row.content_hash,
            AnalysisRequest.id != row.id,
            AnalysisRequest.status == JobStatus.done.value,
            AnalysisResultRow.created_at >= cutoff,
        )
        .order_by(AnalysisResultRow.created_at.desc())
        .limit(1)
    )
    return db.execute(q).scalars().first()


def run_job(db: Session, job_id: str) -> None:
    """Executed by the Celery worker (or in-process when RUN_JOBS_INLINE=true)."""
    row = db.get(AnalysisRequest, job_id)
    if row is None:
        log.warning("Job %s not found", job_id)
        return

    def set_status(st: JobStatus) -> None:
        row.status = st.value
        db.commit()

    def on_partial(result: AnalysisResult) -> None:  # verdict is visible before highlights finish
        _store_result(db, row, result)

    try:
        cached = _find_cached(db, row)
        if cached is not None:  # FR-016: identical input returns the stored result
            result = AnalysisResult.model_validate(cached.result_json)
            row.analyzed_text = cached.request.analyzed_text
            row.scraped_title = cached.request.scraped_title
            row.domain = cached.request.domain
            _store_result(db, row, result, cached=True)
            set_status(JobStatus.done)
            return
        out = run_pipeline(
            InputType(row.input_type), row.content, db=db, on_status=set_status, on_partial=on_partial
        )
        row.analyzed_text = out.analyzed_text
        row.domain = out.domain or row.domain
        row.url = out.url or row.url
        if out.result.scraped:
            row.scraped_title = (out.result.scraped.title or "")[:500] or None
            row.author = (out.result.scraped.author or "")[:300] or None
            row.publish_date = (out.result.scraped.publish_date or "")[:64] or None
        _store_result(db, row, out.result)
        set_status(JobStatus.done)
    except PipelineError as exc:
        row.status, row.error = JobStatus.failed.value, str(exc)
        db.commit()
    except Exception:  # noqa: BLE001
        log.exception("Job %s crashed", job_id)
        db.rollback()
        row = db.get(AnalysisRequest, job_id)
        row.status, row.error = JobStatus.failed.value, "The analysis failed. Try again in a moment."
        db.commit()


def to_job_response(row: AnalysisRequest) -> JobResponse:
    result = AnalysisResult.model_validate(row.result.result_json) if row.result else None
    return JobResponse(job_id=row.id, status=JobStatus(row.status), result=result, error=row.error)


def apply_override(db: Session, row: AnalysisRequest, new_verdict: Verdict) -> tuple[str, str]:
    """Replace the verdict, keeping the original model output (FR-022). Returns (old, new)."""
    res = row.result
    result = AnalysisResult.model_validate(res.result_json)
    old = result.original_verdict or result.verdict
    result.original_verdict = old
    result.verdict = new_verdict
    result.verified_by_fact_checker = True
    _store_result(db, row, result, cached=res.cached)
    return old.value, new_verdict.value


def cleanup_guest_data(db: Session) -> int:
    """NFR-PR-01: remove guest analyses older than the retention window."""
    cutoff = datetime.now(UTC) - timedelta(hours=get_settings().guest_retention_hours)
    rows = db.execute(
        select(AnalysisRequest).where(AnalysisRequest.user_id.is_(None), AnalysisRequest.created_at < cutoff)
    ).scalars().all()
    for r in rows:
        db.delete(r)
    db.commit()
    return len(rows)
