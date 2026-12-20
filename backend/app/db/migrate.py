"""Apply Alembic migrations from code, so `uvicorn app.main:app` works on a fresh database."""
from pathlib import Path

from alembic import command
from alembic.config import Config


def upgrade_to_head() -> None:
    base = Path(__file__).resolve().parents[2]  # backend/
    cfg = Config(str(base / "alembic.ini"))
    cfg.set_main_option("script_location", str(base / "migrations"))
    command.upgrade(cfg, "head")
