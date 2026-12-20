"""/history and /reports: the user's analyses, PDF export, deletion (FR-017, FR-018, FR-020)."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, is_moderator
from app.db.session import get_db
from app.models import AnalysisRequest, AnalysisResultRow, User
from app.schemas.analysis import Verdict
from app.schemas.api import HistoryItem, HistoryPage
from app.services.report_pdf import build_report

router = APIRouter(tags=["history"])


def _title(r: AnalysisRequest) -> str:
    return (r.scraped_title or r.content)[:140]


@router.get("/history", response_model=HistoryPage)
def list_history(
    verdict: Verdict | None = None,
    q: str | None = Query(None, max_length=100),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HistoryPage:
    conds = [AnalysisRequest.user_id == user.id]
    if verdict:
        conds.append(AnalysisResultRow.verdict == verdict.value)
    if q:
        like = f"%{q}%"
        conds.append(or_(AnalysisRequest.content.ilike(like), AnalysisRequest.scraped_title.ilike(like),
                         AnalysisRequest.domain.ilike(like)))  # fmt: skip
    if date_from:
        conds.append(AnalysisRequest.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        conds.append(AnalysisRequest.created_at < datetime.combine(date_to + timedelta(days=1), time.min))

    base = select(AnalysisRequest, AnalysisResultRow).outerjoin(
        AnalysisResultRow, AnalysisResultRow.request_id == AnalysisRequest.id
    ).where(*conds)
    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = db.execute(
        base.order_by(AnalysisRequest.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [
        HistoryItem(
            id=r.id, created_at=r.created_at, input_type=r.input_type, title=_title(r), domain=r.domain,
            status=r.status, verdict=res.verdict if res else None, score=res.final_score if res else None,
            verified_by_fact_checker=bool(res and res.overridden),
        )
        for r, res in rows
    ]  # fmt: skip
    return HistoryPage(items=items, total=total, page=page, page_size=page_size)


@router.delete("/history/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_one(analysis_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    row = db.get(AnalysisRequest, analysis_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Analysis not found.")
    db.delete(row)
    db.commit()


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT)
def delete_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    for row in db.execute(select(AnalysisRequest).where(AnalysisRequest.user_id == user.id)).scalars():
        db.delete(row)
    db.commit()


@router.get("/reports/{analysis_id}/pdf")
def report_pdf(analysis_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    row = db.get(AnalysisRequest, analysis_id)
    if row is None or (row.user_id != user.id and not is_moderator(user)) or row.result is None:
        raise HTTPException(404, "Analysis not found.")
    return Response(
        build_report(row), media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="credibility-report-{analysis_id[:8]}.pdf"'},
    )  # fmt: skip
