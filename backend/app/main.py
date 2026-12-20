import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api import admin, analyze, auth, domains, feedback, history, moderation
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.migrate import upgrade_to_head
from app.db.session import SessionLocal
from app.models import Role, User

log = logging.getLogger(__name__)
settings = get_settings()


def seed_admin() -> None:
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD if it does not exist yet."""
    if not (settings.admin_email and settings.admin_password):
        return
    try:
        with SessionLocal() as db:
            email = settings.admin_email.lower()
            if db.execute(select(User).where(User.email == email)).scalars().first() is None:
                db.add(User(email=email, password_hash=hash_password(settings.admin_password), role=Role.admin))
                db.commit()
                log.info("Created admin account %s", email)
    except Exception:  # noqa: BLE001 - e.g. tables not migrated yet; the API should still start
        log.exception("Could not seed the admin account (has `alembic upgrade head` run?)")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        try:
            upgrade_to_head()
        except Exception:  # noqa: BLE001 - the API still starts; the error explains what to fix
            log.exception("Could not apply database migrations. Check DATABASE_URL (is the database running?)")
    seed_admin()
    yield


app = FastAPI(title="Fake News Detection Platform", version="0.2.0", lifespan=lifespan)  # docs at /docs

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, analyze, history, feedback, moderation, domains, admin):
    app.include_router(module.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    from app.ml.classifier import get_classifier

    return {"status": "ok", "model_version": settings.model_version or get_classifier().version}
