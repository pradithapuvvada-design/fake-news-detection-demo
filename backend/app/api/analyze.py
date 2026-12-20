"""/analyze: submit (FR-002, FR-007, FR-009, FR-015), fetch a job, WebSocket progress."""
import asyncio
import contextlib
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, WebSocket, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import client_ip, get_optional_user, is_moderator, user_from_token
from app.core.rate_limit import limiter
from app.db.session import SessionLocal, get_db
from app.models import AnalysisRequest, User
from app.schemas.analysis import AnalyzeRequest, InputType, JobResponse, JobStatus
from app.services import jobs
from app.services.language import looks_english

log = logging.getLogger(__name__)
router = APIRouter(tags=["analysis"])


def _run_inline(job_id: str) -> None:
    with SessionLocal() as db:
        jobs.run_job(db, job_id)


@router.post("/analyze", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def submit(
    req: AnalyzeRequest,
    request: Request,
    background: BackgroundTasks,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    if user is None:  # FR-007: guests get 5 analyses per hour per IP
        allowed, retry = limiter.hit(f"guest:{client_ip(request)}", s.guest_rate_limit_per_hour)
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry)},
                content={"detail": f"Guests can run {s.guest_rate_limit_per_hour} analyses per hour. "
                                   "Log in or try again later."},
            )  # fmt: skip
    if req.input_type != InputType.url and not looks_english(req.content):
        raise HTTPException(422, "Only English text is supported.")  # FR-009 / assumption A1

    row = jobs.create_request(db, req, user.id if user else None)
    if s.run_jobs_inline or not limiter.redis_ok():  # no Redis -> no Celery: run inside the API process
        background.add_task(_run_inline, row.id)
    else:
        try:
            from app.workers.tasks import analyze_content

            analyze_content.delay(row.id)
        except Exception as exc:  # noqa: BLE001 - no Redis/worker: do the work in this process instead
            log.warning("Celery/Redis unavailable (%s); running job %s inside the API process", exc, row.id)
            background.add_task(_run_inline, row.id)
    return JobResponse(job_id=row.id, status=JobStatus.queued)


def _visible_job(db: Session, job_id: str, user: User | None) -> AnalysisRequest:
    row = db.get(AnalysisRequest, job_id)
    if row is None or (row.user_id and (user is None or (user.id != row.user_id and not is_moderator(user)))):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found.")  # 404 so ids are not leaked
    return row


@router.get("/analyze/{job_id}", response_model=JobResponse)
def get_job(job_id: str, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    return jobs.to_job_response(_visible_job(db, job_id, user))


@router.websocket("/ws/jobs/{job_id}")
async def job_socket(ws: WebSocket, job_id: str, token: str | None = Query(None)):
    """Pushes the job state whenever it changes; closes when the job is done or failed (FR-015)."""
    await ws.accept()
    last = None
    try:
        for _ in range(240):  # at most ~2 minutes
            with SessionLocal() as db:
                user = user_from_token(db, token)
                try:
                    row = _visible_job(db, job_id, user)
                except HTTPException:
                    await ws.send_json({"detail": "Job not found."})
                    break
                payload = jobs.to_job_response(row).model_dump(mode="json")
            n_tokens = len(payload["result"]["shap_tokens"]) if payload["result"] else 0
            fingerprint = (payload["status"], bool(payload["result"]), n_tokens)
            if fingerprint != last:
                await ws.send_json(payload)
                last = fingerprint
            if payload["status"] in (JobStatus.done.value, JobStatus.failed.value):
                break
            await asyncio.sleep(0.5)
    except Exception:  # noqa: BLE001 - client went away
        pass
    finally:
        with contextlib.suppress(Exception):
            await ws.close()
