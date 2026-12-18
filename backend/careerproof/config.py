"""Runtime settings, read from environment variables.

Nothing secret has a default. The optional LLM layer stays off unless both a
provider and its key are configured.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # Optional: load backend/.env when python-dotenv is installed.
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except Exception:  # pragma: no cover - dotenv is optional
    pass


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _max_file_bytes() -> int:
    """Largest CV file accepted, however it arrives (default 12 MB)."""
    return max(1, _int_env("CAREERPROOF_MAX_UPLOAD_MB", 12)) * 1024 * 1024


def _max_upload_bytes() -> int:
    """Largest CV sent directly in the request body.

    Vercel Functions reject request bodies over 4.5 MB before the app sees them,
    so on Vercel direct uploads stop at 4 MB and larger files go through Vercel
    Blob instead (see careerproof/blob.py).
    """
    limit = _max_file_bytes()
    if os.environ.get("VERCEL"):
        limit = min(limit, 4 * 1024 * 1024)
    return limit


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


def _on_vercel() -> bool:
    return bool(os.environ.get("VERCEL"))


@dataclass(frozen=True)
class Settings:
    max_upload_bytes: int = field(default_factory=_max_upload_bytes)
    max_file_bytes: int = field(default_factory=_max_file_bytes)
    # Vercel Blob, for CVs larger than a direct request allows. Set automatically
    # by Vercel when a Blob store is connected to the project.
    blob_token: str = field(default_factory=lambda: os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip())
    blob_access: str = field(default_factory=lambda: os.environ.get("CAREERPROOF_BLOB_ACCESS", "private").strip().lower() or "private")
    max_pdf_pages: int = field(default_factory=lambda: _int_env("CAREERPROOF_MAX_PDF_PAGES", 15))
    max_cv_chars: int = 60_000
    max_jd_chars: int = 20_000
    min_cv_words: int = 30
    min_jd_words: int = 12
    llm_provider: str = field(default_factory=lambda: os.environ.get("CAREERPROOF_LLM_PROVIDER", "").strip().lower())
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", "").strip())
    llm_model: str = field(default_factory=lambda: os.environ.get("CAREERPROOF_LLM_MODEL", "").strip())
    llm_timeout_seconds: float = field(default_factory=lambda: float(_int_env("CAREERPROOF_LLM_TIMEOUT", 45)))
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip()
            for o in os.environ.get(
                "CAREERPROOF_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        )
    )
    # --- Accounts and storage (MongoDB) ---------------------------------
    # MONGODB_URI is the connection string (e.g. from MongoDB Atlas). Without it,
    # local development falls back to an in-memory database (mongomock), which
    # is lost when the server stops. Deployments (VERCEL set, or
    # CAREERPROOF_REQUIRE_DB=1) refuse to fall back and report a clear error.
    mongodb_uri: str = field(default_factory=lambda: os.environ.get("MONGODB_URI", "").strip())
    mongodb_db: str = field(default_factory=lambda: os.environ.get("MONGODB_DB", "careerproof").strip() or "careerproof")
    require_db: bool = field(default_factory=lambda: _bool_env("CAREERPROOF_REQUIRE_DB", _on_vercel()))
    # Signs session and guest cookies. Required in deployments; in local
    # development a random per-process secret is used when it is not set.
    auth_secret: str = field(default_factory=lambda: os.environ.get("CAREERPROOF_AUTH_SECRET", "").strip())
    cookie_secure: bool = field(default_factory=lambda: _bool_env("CAREERPROOF_COOKIE_SECURE", _on_vercel()))
    session_days: int = field(default_factory=lambda: _int_env("CAREERPROOF_SESSION_DAYS", 14))
    max_cvs_per_user: int = field(default_factory=lambda: _int_env("CAREERPROOF_MAX_CVS_PER_USER", 20))
    # Guests may use exactly one CV. The limit is tied to a signed guest cookie;
    # optionally also to a hash of the client IP (off by default, because many
    # Nepali ISPs and campus networks share one public IP across users).
    guest_ip_limit: bool = field(default_factory=lambda: _bool_env("CAREERPROOF_GUEST_IP_LIMIT", False))
    frontend_dist: Path = field(
        default_factory=lambda: Path(
            os.environ.get(
                "CAREERPROOF_FRONTEND_DIST",
                str(Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"),
            )
        )
    )


def get_settings() -> Settings:
    return Settings()
