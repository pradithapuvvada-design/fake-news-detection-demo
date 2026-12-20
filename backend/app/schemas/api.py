"""Request/response models for everything except the analysis contract (see analysis.py)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.analysis import Verdict


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool = True
    created_at: datetime | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class HistoryItem(BaseModel):
    id: str
    created_at: datetime
    input_type: str
    title: str
    domain: str | None = None
    status: str
    verdict: Verdict | None = None
    score: float | None = None
    verified_by_fact_checker: bool = False


class HistoryPage(BaseModel):
    items: list[HistoryItem]
    total: int
    page: int
    page_size: int


class FeedbackRequest(BaseModel):
    analysis_id: str
    vote: Literal["correct", "incorrect"]
    comment: str | None = Field(None, max_length=1000)


class FeedbackOut(BaseModel):
    analysis_id: str
    vote: str
    comment: str | None = None


class QueueItem(BaseModel):
    id: str
    created_at: datetime
    title: str
    domain: str | None = None
    verdict: Verdict
    score: float
    incorrect_votes: int
    correct_votes: int
    reasons: list[str]


class FeedbackComment(BaseModel):
    vote: str
    comment: str | None = None
    created_at: datetime


class ModerationDetail(BaseModel):
    id: str
    input_type: str
    content: str
    analyzed_text: str | None = None
    result: dict
    feedback: list[FeedbackComment]
    actions: list[dict]


class OverrideRequest(BaseModel):
    analysis_id: str
    new_verdict: Verdict
    reason: str = Field(min_length=5, max_length=1000)


class DomainIn(BaseModel):
    list_type: Literal["trusted", "flagged", "neutral"]
    trust_score: float | None = Field(None, ge=0, le=1)


class DomainOut(BaseModel):
    domain: str
    list_type: str
    trust_score: float | None = None
    updated_at: datetime | None = None


class UserUpdate(BaseModel):
    role: Literal["registered", "factchecker", "admin"] | None = None
    is_active: bool | None = None
