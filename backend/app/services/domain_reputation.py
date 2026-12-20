"""WHOIS domain age + trusted/flagged lists (FR-014). Every failure degrades gracefully."""
import logging
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import DomainReputation
from app.schemas.analysis import DomainInfo

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="whois")


def normalize_domain(host: str) -> str:
    host = host.lower().strip().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def _candidates(domain: str) -> list[str]:
    """news.example.co.uk -> [news.example.co.uk, example.co.uk, co.uk]; most specific first."""
    parts = domain.split(".")
    return [".".join(parts[i:]) for i in range(len(parts) - 1)] or [domain]


def whois_created(domain: str) -> datetime | None:
    s = get_settings()
    if not s.whois_enabled:
        return None
    try:
        import whois

        fut = _pool.submit(whois.whois, domain)
        data = fut.result(timeout=s.whois_timeout_seconds)
        created = data.creation_date
        if isinstance(created, list):
            created = min(c for c in created if c) if created else None
        if created is None:
            return None
        return created if created.tzinfo else created.replace(tzinfo=UTC)
    except FutureTimeout:
        log.info("WHOIS timed out for %s", domain)
    except Exception as exc:  # noqa: BLE001
        log.info("WHOIS failed for %s: %s", domain, exc)
    return None


def trust_from(list_type: str | None, age_days: int | None, manual: float | None) -> float | None:
    """Combine the list entry and the domain age into a 0-1 trust score (None = no signal)."""
    if manual is not None:
        return manual
    base = {"trusted": 0.9, "flagged": 0.1}.get(list_type or "")
    if age_days is None:
        return base
    s = get_settings()
    if age_days < s.young_domain_days:
        age_score = 0.25
    elif age_days < 365:
        age_score = 0.45
    elif age_days < 3 * 365:
        age_score = 0.6
    else:
        age_score = 0.7
    if base is None:
        return age_score
    return round(0.7 * base + 0.3 * age_score, 3)


def lookup(domain: str | None, db: Session | None = None) -> DomainInfo:
    if not domain:
        return DomainInfo()
    domain = normalize_domain(domain)
    entry = None
    if db is not None:
        for cand in _candidates(domain):
            entry = db.get(DomainReputation, cand)
            if entry:
                break
    created = whois_created(domain)
    age_days = (datetime.now(UTC) - created).days if created else None
    list_type = entry.list_type if entry else None
    return DomainInfo(
        domain=domain,
        available=created is not None,
        age_days=age_days,
        list_type=list_type or ("neutral" if created else None),
        trust_score=trust_from(list_type, age_days, entry.trust_score if entry else None),
    )
