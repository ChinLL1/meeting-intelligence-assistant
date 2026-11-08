"""Backend settings, read once from environment variables (and backend/.env if present).

Every value has a default that works for local development against docker-compose.yml,
so a fresh checkout starts without any configuration. See .env.example for the full list.
"""

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_ROOT / ".env")


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    # the default matches the backend-db container in docker-compose.yml, seen from the host
    database_url: str = field(default_factory=lambda: os.environ.get(
        "BACKEND_DATABASE_URL",
        "postgresql+psycopg://backend:backend_dev_password@localhost:5433/backend",
    ))

    # signs access tokens. Without one a random secret is generated per process, which is
    # safe but logs everyone out on restart; set it for anything longer-lived than a demo
    jwt_secret: str = field(default_factory=lambda: os.environ.get(
        "BACKEND_JWT_SECRET") or secrets.token_urlsafe(48))
    access_token_minutes: int = field(default_factory=lambda: int(os.environ.get(
        "BACKEND_ACCESS_TOKEN_MINUTES", "15")))
    refresh_token_days: int = field(default_factory=lambda: int(os.environ.get(
        "BACKEND_REFRESH_TOKEN_DAYS", "7")))
    # the refresh cookie is only sent over HTTPS when this is on; off for http://localhost
    cookie_secure: bool = field(default_factory=lambda: os.environ.get(
        "BACKEND_COOKIE_SECURE", "false").lower() == "true")

    # browser origins allowed to call the API (the Vite dev server by default)
    cors_origins: list[str] = field(default_factory=lambda: _csv(os.environ.get(
        "BACKEND_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")))

    # where uploaded transcript files are kept (object storage, on local disk for now)
    storage_dir: Path = field(default_factory=lambda: Path(os.environ.get(
        "BACKEND_STORAGE_DIR", str(BACKEND_ROOT / "storage"))))
    max_upload_bytes: int = field(default_factory=lambda: int(os.environ.get(
        "BACKEND_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024))))
    # kept equal to the parsers the Knowledge Assistant Service has (parsing/transcript.py)
    allowed_extensions: list[str] = field(default_factory=lambda: [
        ext.lower() for ext in _csv(os.environ.get("BACKEND_ALLOWED_EXTENSIONS", ".vtt,.docx,.txt"))])

    ai_service_url: str = field(default_factory=lambda: os.environ.get(
        "AI_SERVICE_URL", "http://127.0.0.1:8001"))
    # one /processing/process call reads the whole transcript in one LLM request, which can take a while
    ai_service_timeout: float = field(default_factory=lambda: float(os.environ.get(
        "AI_SERVICE_TIMEOUT_SECONDS", "180")))
    kas_url: str = field(default_factory=lambda: os.environ.get(
        "KAS_URL", "http://127.0.0.1:8002"))
    # indexing embeds the whole transcript with BGE-M3, which is slow without a GPU
    kas_timeout: float = field(default_factory=lambda: float(os.environ.get(
        "KAS_TIMEOUT_SECONDS", "300")))


settings = Settings()
