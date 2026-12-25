from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Zero-config default: a local SQLite file. Docker/production set DATABASE_URL to PostgreSQL.
    database_url: str = "sqlite:///./fnd.db"
    auto_migrate: bool = True  # apply Alembic migrations when the API starts
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True  # False -> in-memory rate limiting (tests, quick local runs)
    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"

    # Auth (FR-001, NFR-S-01)
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    reset_token_minutes: int = 30
    bcrypt_rounds: int = 12
    admin_email: str = ""  # optional: seeds an admin account at start-up
    admin_password: str = ""

    # Verdict logic (SRS Appendix A.2). Final values decided in TBD-03.
    uncertain_low: float = 40.0
    uncertain_high: float = 60.0
    weight_roberta: float = 0.60
    weight_stylometric: float = 0.25
    weight_domain: float = 0.15

    # Limits and jobs
    guest_rate_limit_per_hour: int = 50  # FR-007
    trust_proxy_headers: bool = False  # True behind nginx/a load balancer (reads X-Forwarded-For)
    run_jobs_inline: bool = False  # True -> run analysis in the API process (no Celery needed)
    # Even when False, the API falls back to in-process jobs if Redis/Celery is unreachable (see api/analyze.py).
    cache_ttl_hours: int = 24  # FR-016
    guest_retention_hours: int = 24  # NFR-PR-01

    # Scraper (FR-003, FR-010, NFR-S-03)
    scrape_timeout_seconds: float = 4.0
    scrape_max_bytes: int = 10 * 1024 * 1024
    scrape_max_redirects: int = 3
    scrape_user_agent: str = "FakeNewsDetectorBot/0.1 (+student project; respects robots.txt)"
    respect_robots_txt: bool = True

    # Domain reputation (FR-014)
    whois_enabled: bool = True
    whois_timeout_seconds: float = 3.0
    young_domain_days: int = 180

    # ML artifacts
    model_dir: str = "artifacts"  # baseline.joblib, stylometric.joblib, roberta/ live here
    roberta_dir: str = ""  # defaults to <model_dir>/roberta
    explain_max_words: int = 400  # I-02: cap explanation work on long inputs
    model_version: str = ""  # optional override of the reported version

    # Optional e-mail for password reset (FR-008). Without SMTP the link is written to the log.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@fake-news-detector.local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
