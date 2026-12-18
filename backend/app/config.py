"""Application configuration sourced from env (GAMES_ prefix) and an optional .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


def _find_env_file() -> tuple[str, ...]:
    """A CWD-local .env, then the first .env above backend/app (the repo root in a checkout)."""
    candidates: list[str] = [".env"]
    for parent in Path(__file__).resolve().parents:
        env_path = parent / ".env"
        if env_path.is_file():
            candidates.append(str(env_path))
            break
    return tuple(candidates)


# Defaults that are public in this repo. Production must override them.
DEV_JWT_SECRET = "dev-only-not-secret-change-me"
DEV_DB_PASSWORD = "changeme"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        env_prefix="GAMES_",
        extra="ignore",
        case_sensitive=False,
    )

    ENV: str = "development"
    # Unset means on, except in production.
    ENABLE_DOCS: bool | None = None

    DATABASE_URL: str = "postgresql+asyncpg://games:changeme@localhost:5432/games"

    # Sessions: a signed JWT in an HttpOnly cookie, renewed by requests once it is a day old.
    JWT_SECRET: str = DEV_JWT_SECRET
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_DAYS: int = 30
    COOKIE_SECURE: bool = False

    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    GOOGLE_REDIRECT_URI: str | None = None

    # Comma-separated emails that can do everything (add games, edit manager lists, see the
    # audit log). The real list lives in the deployment's Secret, not in this repo.
    SUPER_ADMINS: str = ""

    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:8000"

    # Reconciler (app/services/reconciler.py).
    RECONCILER_ENABLED: bool = True
    RECONCILE_INTERVAL_SECONDS: int = 60
    # Observe only: log and audit what it would scale, change nothing.
    RECONCILER_DRY_RUN: bool = False
    # How the app reaches the Kubernetes API: "incluster" (the pod's service account),
    # "kubeconfig" (local dev against a cluster) or "disabled" (no cluster; status Unknown).
    K8S_MODE: str = "incluster"
    K8S_TIMEOUT_SECONDS: float = 10.0
    # /api/status/<slug> tolerates a game that is still stopping for this long after it was
    # scaled to 0 (Minecraft saves for up to 90 s on stop; ARK saves first too).
    STOP_GRACE_MINUTES: int = 5

    # The site's own address, for links in emails (the investigate button).
    PUBLIC_URL: str = "http://localhost:5173"

    # Issue reports (app/services/reports.py). With CF_EMAIL_TOKEN set, email goes out through
    # Cloudflare's Email Service REST API; otherwise over SMTP with TLS (port 465, implicit TLS;
    # 587 uses STARTTLS). Neither configured: reports are still stored and shown to super
    # admins, just not emailed.
    REPORT_EMAIL_TO: str = ""
    # Cloudflare Email Service: an account API token with Email Sending: Edit only. Sends to
    # verified destination addresses are free; the sender must be on a domain with Email
    # Routing (markcheli.com).
    CF_EMAIL_TOKEN: str = ""
    CF_ACCOUNT_ID: str = "03fc0a130c2b015a68c69d62ee458a10"
    CF_EMAIL_FROM: str = "games@markcheli.com"
    CF_EMAIL_FROM_NAME: str = "Games portal"
    CF_API_BASE: str = "https://api.cloudflare.com/client/v4"
    CF_EMAIL_TIMEOUT_SECONDS: float = 15.0
    SMTP_HOST: str = ""
    SMTP_PORT: int = 465
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_TIMEOUT_SECONDS: float = 15.0
    # The "Investigate with an agent" link: signed, single use, expires after this long.
    INVESTIGATE_TOKEN_HOURS: int = 72
    # Where a confirmed investigation is sent (a fixed-purpose route on the Session dispatch
    # bus) and its bearer token. Unset: the confirm page records the request and shows the
    # brief for Mark to start by hand.
    DISPATCH_URL: str = ""
    DISPATCH_TOKEN: str = ""

    @field_validator("ENABLE_DOCS", "GOOGLE_REDIRECT_URI", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        return None if v in ("", None) else v

    @property
    def allowed_origins_list(self) -> list[str]:
        return [s.strip() for s in self.ALLOWED_ORIGINS.split(",") if s.strip()]

    @property
    def super_admins(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.SUPER_ADMINS.split(",") if e.strip())

    @property
    def email_provider(self) -> str | None:
        """Cloudflare when its token and account are set, else SMTP when that is, else None."""
        if self.CF_EMAIL_TOKEN and self.CF_ACCOUNT_ID and self.CF_EMAIL_FROM:
            return "cloudflare"
        if self.SMTP_HOST and self.SMTP_PASSWORD:
            return "smtp"
        return None

    @property
    def email_configured(self) -> bool:
        return bool(self.REPORT_EMAIL_TO and self.email_provider)

    @property
    def dispatch_configured(self) -> bool:
        return bool(self.DISPATCH_URL and self.DISPATCH_TOKEN)

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_DOCS is None:
            return not self.is_production
        return self.ENABLE_DOCS


def check_production_settings(s: Settings) -> list[str]:
    """Errors that stop a production start (the defaults above are public)."""
    if not s.is_production:
        return []
    errors = []
    if s.JWT_SECRET in (DEV_JWT_SECRET, "") or len(s.JWT_SECRET) < 32:
        errors.append("GAMES_JWT_SECRET is the default or shorter than 32 characters.")
    if make_url(s.DATABASE_URL).password == DEV_DB_PASSWORD:
        errors.append("GAMES_DATABASE_URL uses the default database password.")
    if not s.COOKIE_SECURE:
        errors.append("GAMES_COOKIE_SECURE must be true in production.")
    if not s.super_admins:
        errors.append("GAMES_SUPER_ADMINS is empty: nobody could manage the portal.")
    return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
