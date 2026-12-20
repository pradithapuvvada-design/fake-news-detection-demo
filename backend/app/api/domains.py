"""/domains: trusted and flagged domain lists (FR-024). Changes apply to the next analysis."""
import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.db.session import get_db
from app.models import DomainReputation, Role, User
from app.schemas.api import DomainIn, DomainOut
from app.services.domain_reputation import normalize_domain

router = APIRouter(prefix="/domains", tags=["domains"])
staff = require_role(Role.factchecker)
_DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")


def _out(d: DomainReputation) -> DomainOut:
    return DomainOut(domain=d.domain, list_type=d.list_type, trust_score=d.trust_score, updated_at=d.updated_at)


@router.get("", response_model=list[DomainOut])
def list_domains(_: User = Depends(staff), db: Session = Depends(get_db)):
    return [_out(d) for d in db.execute(select(DomainReputation).order_by(DomainReputation.domain)).scalars()]


@router.put("/{domain}", response_model=DomainOut)
def upsert_domain(domain: str, body: DomainIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    name = normalize_domain(domain)
    if not _DOMAIN_RE.match(name):
        raise HTTPException(422, "Enter a domain like example.com.")
    entry = db.get(DomainReputation, name)
    if entry is None:
        entry = DomainReputation(domain=name)
        db.add(entry)
    entry.list_type, entry.trust_score, entry.updated_by = body.list_type, body.trust_score, user.id
    db.commit()
    return _out(entry)


@router.delete("/{domain}", status_code=status.HTTP_204_NO_CONTENT)
def delete_domain(domain: str, _: User = Depends(staff), db: Session = Depends(get_db)) -> None:
    entry = db.get(DomainReputation, normalize_domain(domain))
    if entry is None:
        raise HTTPException(404, "Domain not found.")
    db.delete(entry)
    db.commit()
