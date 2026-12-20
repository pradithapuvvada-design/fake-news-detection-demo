"""SQLAlchemy models (SRS section 3.5). Import everything here so Alembic can discover it."""
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class Role:
    registered = "registered"
    factchecker = "factchecker"
    admin = "admin"
    ALL = (registered, factchecker, admin)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20), default=Role.registered)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AnalysisRequest(Base):
    """One submission. Its id doubles as the job id and the public analysis id."""

    __tablename__ = "analysis_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    input_type: Mapped[str] = mapped_column(String(10))
    content: Mapped[str] = mapped_column(Text)  # what the user submitted (text, headline or URL)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    analyzed_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # scraped or pasted text
    scraped_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    author: Mapped[str | None] = mapped_column(String(300), nullable=True)
    publish_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    result: Mapped["AnalysisResultRow | None"] = relationship(
        back_populates="request", uselist=False, cascade="all, delete-orphan"
    )


class AnalysisResultRow(Base):
    __tablename__ = "analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_requests.id", ondelete="CASCADE"), unique=True
    )
    verdict: Mapped[str] = mapped_column(String(10), index=True)
    final_score: Mapped[float] = mapped_column(Float)
    roberta_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    stylometric_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    domain_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    sensationalism: Mapped[float] = mapped_column(Float, default=0.0)
    clickbait_flag: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    sentiment: Mapped[str] = mapped_column(String(10), default="neutral")
    shap_json: Mapped[list | None] = mapped_column(JSON, nullable=True)
    result_json: Mapped[dict] = mapped_column(JSON)  # full AnalysisResult as returned by the API
    model_version: Mapped[str] = mapped_column(String(80))
    original_verdict: Mapped[str | None] = mapped_column(String(10), nullable=True)  # set on override
    overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    request: Mapped[AnalysisRequest] = relationship(back_populates="result")


class DomainReputation(Base):
    __tablename__ = "domain_reputation"

    domain: Mapped[str] = mapped_column(String(255), primary_key=True)
    list_type: Mapped[str] = mapped_column(String(10), default="neutral")  # trusted | flagged | neutral
    whois_created_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trust_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class UserFeedback(Base):
    __tablename__ = "user_feedback"
    __table_args__ = (UniqueConstraint("request_id", "user_id", name="uq_feedback_request_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_requests.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    vote: Mapped[str] = mapped_column(String(10))  # correct | incorrect
    comment: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModerationAction(Base):
    """Audit log of verdict overrides. Rows are never edited or deleted by the application."""

    __tablename__ = "moderation_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    request_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_requests.id", ondelete="CASCADE"), index=True
    )
    moderator_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    old_verdict: Mapped[str] = mapped_column(String(10))
    new_verdict: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


Index("ix_requests_user_created", AnalysisRequest.user_id, AnalysisRequest.created_at)
