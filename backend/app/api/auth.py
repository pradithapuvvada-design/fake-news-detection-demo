"""/auth: register, login, refresh, me, delete account, password reset (FR-001, FR-006, FR-008)."""
import logging
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    new_reset_token,
    verify_password,
)
from app.db.session import get_db
from app.models import PasswordResetToken, Role, User
from app.schemas.api import (
    ForgotPasswordRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_access_token(user.id, user.role), refresh_token=create_refresh_token(user.id))


def _user_out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, role=u.role, is_active=u.is_active, created_at=u.created_at)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> UserOut:
    email = body.email.lower()
    if db.execute(select(User).where(User.email == email)).scalars().first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(body.password), role=Role.registered)
    db.add(user)
    db.commit()
    return _user_out(user)


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> TokenResponse:
    user = db.execute(select(User).where(User.email == form.username.lower())).scalars().first()
    if not user or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect.", headers={"WWW-Authenticate": "Bearer"}
        )
    return _tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        claims = decode_token(body.refresh_token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Log in again.") from exc
    user = db.get(User, claims.get("sub")) if claims.get("type") == "refresh" else None
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Log in again.")
    return _tokens(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return _user_out(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> None:
    """Deletes the account and, through cascades, history, results and feedback (FR-008)."""
    db.delete(user)
    db.commit()


def _send_reset_email(email: str, link: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        log.warning("SMTP is not configured. Password reset link for %s: %s", email, link)
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "Reset your password", s.smtp_from, email
    msg.set_content(f"Use this link to choose a new password. It works once and expires in "
                    f"{s.reset_token_minutes} minutes:\n\n{link}\n")  # fmt: skip
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except Exception:  # noqa: BLE001
        log.exception("Could not send the password reset e-mail")


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordRequest, tasks: BackgroundTasks, db: Session = Depends(get_db)) -> dict:
    """Always answers the same way so the endpoint does not reveal which emails have accounts."""
    s = get_settings()
    user = db.execute(select(User).where(User.email == body.email.lower())).scalars().first()
    if user and user.is_active:
        raw, hashed = new_reset_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hashed,
                                  expires_at=datetime.now(UTC) + timedelta(minutes=s.reset_token_minutes)))  # fmt: skip
        db.commit()
        tasks.add_task(_send_reset_email, user.email, f"{s.frontend_url}/?reset_token={raw}")
    return {"detail": "If that email has an account, a reset link is on its way."}


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    tok = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token))
    ).scalars().first()
    expires = tok.expires_at.replace(tzinfo=UTC) if tok and tok.expires_at.tzinfo is None else (tok.expires_at if tok else None)
    if not tok or tok.used or expires < datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired.")
    user = db.get(User, tok.user_id)
    user.password_hash = hash_password(body.new_password)
    tok.used = True
    db.commit()
    return {"detail": "Password updated. You can log in now."}
