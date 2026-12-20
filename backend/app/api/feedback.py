"""/feedback: users vote whether a result was right (FR-019)."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, is_moderator
from app.db.session import get_db
from app.models import AnalysisRequest, User, UserFeedback
from app.schemas.api import FeedbackOut, FeedbackRequest

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_200_OK)
def submit_feedback(body: FeedbackRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One vote per user per result; sending it again edits the earlier vote."""
    row = db.get(AnalysisRequest, body.analysis_id)
    if row is None or row.result is None or (
        row.user_id not in (None, user.id) and not is_moderator(user)
    ):
        raise HTTPException(404, "Analysis not found.")
    fb = db.execute(
        select(UserFeedback).where(UserFeedback.request_id == row.id, UserFeedback.user_id == user.id)
    ).scalars().first()
    if fb is None:
        fb = UserFeedback(request_id=row.id, user_id=user.id, vote=body.vote, comment=body.comment)
        db.add(fb)
    else:
        fb.vote, fb.comment = body.vote, body.comment
    db.commit()
    return FeedbackOut(analysis_id=row.id, vote=fb.vote, comment=fb.comment)


@router.get("/{analysis_id}", response_model=FeedbackOut | None)
def my_feedback(analysis_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    fb = db.execute(
        select(UserFeedback).where(UserFeedback.request_id == analysis_id, UserFeedback.user_id == user.id)
    ).scalars().first()
    return FeedbackOut(analysis_id=analysis_id, vote=fb.vote, comment=fb.comment) if fb else None
