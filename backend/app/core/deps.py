"""Authentication and role checks (FR-001, FR-006)."""
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_token
from app.db.session import get_db
from app.models import Role, User

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)
_RANK = {Role.registered: 1, Role.factchecker: 2, Role.admin: 3}


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    try:
        claims = decode_token(token)
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "access":
        return None
    user = db.get(User, claims.get("sub"))
    return user if user and user.is_active else None


def get_optional_user(token: str | None = Depends(oauth2), db: Session = Depends(get_db)) -> User | None:
    """Guests are allowed; an invalid or expired token is treated as 'not logged in'."""
    return user_from_token(db, token)


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Log in to continue.", headers={"WWW-Authenticate": "Bearer"}
        )
    return user


def require_role(minimum: str):
    """Allow `minimum` and anything above it (registered < factchecker < admin)."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if _RANK.get(user.role, 0) < _RANK[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this.")
        return user

    return checker


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def is_moderator(user: User | None) -> bool:
    return user is not None and _RANK.get(user.role, 0) >= _RANK[Role.factchecker]
