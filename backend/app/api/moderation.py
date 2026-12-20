"""/moderation: review queue, verdict override with audit trail, dataset export (FR-021, FR-022, FR-023)."""
import csv
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.db.session import get_db
from app.models import (
    AnalysisRequest,
    AnalysisResultRow,
    ModerationAction,
    Role,
    User,
    UserFeedback,
)
from app.schemas.analysis import Verdict
from app.schemas.api import FeedbackComment, ModerationDetail, OverrideRequest, QueueItem
from app.services import jobs

router = APIRouter(prefix="/moderation", tags=["moderation"])
staff = require_role(Role.factchecker)


@router.get("/queue", response_model=list[QueueItem])
def queue(
    reason: Literal["low_confidence", "feedback"] | None = None,
    sort: Literal["confidence", "feedback", "date"] = "date",
    limit: int = Query(100, ge=1, le=500),
    _: User = Depends(staff),
    db: Session = Depends(get_db),
) -> list[QueueItem]:
    """Results the model was unsure about (UNCERTAIN) or that users marked incorrect. Overridden items leave the queue."""
    votes = (
        select(
            UserFeedback.request_id.label("rid"),
            func.sum(case((UserFeedback.vote == "incorrect", 1), else_=0)).label("bad"),
            func.sum(case((UserFeedback.vote == "correct", 1), else_=0)).label("good"),
        )
        .group_by(UserFeedback.request_id)
        .subquery()
    )
    q = (
        select(AnalysisRequest, AnalysisResultRow, func.coalesce(votes.c.bad, 0), func.coalesce(votes.c.good, 0))
        .join(AnalysisResultRow, AnalysisResultRow.request_id == AnalysisRequest.id)
        .outerjoin(votes, votes.c.rid == AnalysisRequest.id)
        .where(AnalysisResultRow.overridden.is_(False), AnalysisRequest.status == "done")
    )
    items: list[QueueItem] = []
    for req, res, bad, good in db.execute(q).all():
        reasons = []
        if res.verdict == Verdict.UNCERTAIN.value:
            reasons.append("low_confidence")
        if bad:
            reasons.append("feedback")
        if not reasons or (reason and reason not in reasons):
            continue
        items.append(QueueItem(
            id=req.id, created_at=req.created_at, title=(req.scraped_title or req.content)[:140],
            domain=req.domain, verdict=Verdict(res.verdict), score=res.final_score,
            incorrect_votes=int(bad), correct_votes=int(good), reasons=reasons,
        ))  # fmt: skip
    if sort == "confidence":  # least decisive first: closest to the middle of the uncertainty band
        items.sort(key=lambda i: abs(i.score - 50))
    elif sort == "feedback":
        items.sort(key=lambda i: (-i.incorrect_votes, -i.correct_votes))
    else:
        items.sort(key=lambda i: i.created_at, reverse=True)
    return items[:limit]


@router.get("/export")
def export_dataset(
    format: Literal["csv", "json"] = "csv", _: User = Depends(staff), db: Session = Depends(get_db)
) -> Response:
    """Reviewed samples only: text, original model verdict, final label. No user identity (FR-023)."""
    rows = db.execute(
        select(AnalysisRequest, AnalysisResultRow)
        .join(AnalysisResultRow, AnalysisResultRow.request_id == AnalysisRequest.id)
        .where(AnalysisResultRow.overridden.is_(True))
    ).all()
    data = [
        {
            "text": req.analyzed_text or req.content,
            "model_verdict": res.original_verdict,
            "final_label": res.verdict,
            "model_score": (res.result_json or {}).get("score"),
            "domain": req.domain,
        }
        for req, res in rows
    ]
    if format == "json":
        import json

        return Response(json.dumps(data, indent=2), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="reviewed-samples.json"'})  # fmt: skip
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["text", "model_verdict", "final_label", "model_score", "domain"])
    writer.writeheader()
    writer.writerows(data)
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="reviewed-samples.csv"'})  # fmt: skip


@router.get("/{analysis_id}", response_model=ModerationDetail)
def detail(analysis_id: str, _: User = Depends(staff), db: Session = Depends(get_db)) -> ModerationDetail:
    req = db.get(AnalysisRequest, analysis_id)
    if req is None or req.result is None:
        raise HTTPException(404, "Analysis not found.")
    fb = db.execute(select(UserFeedback).where(UserFeedback.request_id == req.id)).scalars().all()
    actions = db.execute(
        select(ModerationAction, User.email)
        .outerjoin(User, User.id == ModerationAction.moderator_id)
        .where(ModerationAction.request_id == req.id)
        .order_by(ModerationAction.created_at)
    ).all()
    return ModerationDetail(
        id=req.id, input_type=req.input_type, content=req.content, analyzed_text=req.analyzed_text,
        result=req.result.result_json,
        feedback=[FeedbackComment(vote=f.vote, comment=f.comment, created_at=f.created_at) for f in fb],
        actions=[{"old_verdict": a.old_verdict, "new_verdict": a.new_verdict, "reason": a.reason,
                  "moderator": email, "created_at": a.created_at.isoformat()} for a, email in actions],
    )  # fmt: skip


@router.post("/override", response_model=dict)
def override(body: OverrideRequest, mod: User = Depends(staff), db: Session = Depends(get_db)) -> dict:
    """Sets the final verdict; the original model verdict is kept and the action is logged."""
    req = db.get(AnalysisRequest, body.analysis_id)
    if req is None or req.result is None:
        raise HTTPException(404, "Analysis not found.")
    current = Verdict(req.result.verdict)
    old, new = jobs.apply_override(db, req, body.new_verdict)
    db.add(ModerationAction(request_id=req.id, moderator_id=mod.id, old_verdict=current.value,
                            new_verdict=new, reason=body.reason))  # fmt: skip
    db.commit()
    return {"analysis_id": req.id, "original_verdict": old, "verdict": new, "verified_by_fact_checker": True}
