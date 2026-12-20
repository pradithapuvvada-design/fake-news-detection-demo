"""/admin: user and role management (Admin only, FR-006)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.db.session import get_db
from app.models import Role, User
from app.schemas.api import UserOut, UserUpdate

router = APIRouter(prefix="/admin", tags=["admin"])


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, role=u.role, is_active=u.is_active, created_at=u.created_at)


@router.get("/users", response_model=list[UserOut])
def list_users(_: User = Depends(require_role(Role.admin)), db: Session = Depends(get_db)):
    return [_out(u) for u in db.execute(select(User).order_by(User.created_at)).scalars()]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, admin: User = Depends(require_role(Role.admin)),
                db: Session = Depends(get_db)):  # fmt: skip
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    if user.id == admin.id and (body.role not in (None, Role.admin) or body.is_active is False):
        raise HTTPException(400, "You cannot remove your own admin access.")
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    db.commit()
    return _out(user)
