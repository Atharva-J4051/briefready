import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

# Read the values from the .env file (if it exists)
load_dotenv()


class Settings:
    """All app settings in one place. Values come from environment variables."""

    def __init__(self) -> None:
        self.ENV: str = os.getenv("ENV", "dev")

        # Database address (SQLite file by default; use temp dir on Vercel if no DB env var is set)
        _vercel_db = f"sqlite:///{(Path(tempfile.gettempdir()) / 'briefready.db').as_posix()}"
        _default_db = _vercel_db if os.getenv("VERCEL") else "sqlite:///./briefready.db"
        _db_url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or _default_db
        self.DATABASE_URL: str = "postgresql://" + _db_url[len("postgres://"):] if _db_url.startswith("postgres://") else _db_url

        # The JWT secret signs login tokens. Only dev may use the fallback.
        jwt_secret = os.getenv("JWT_SECRET")
        if not jwt_secret:
            if self.ENV == "prod":
                raise RuntimeError("JWT_SECRET must be set when ENV is prod")
            jwt_secret = "dev-secret"
        self.JWT_SECRET: str = jwt_secret

        # The first admin user, created on startup
        self.ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "admin@example.com")
        self.ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "change-me-too")

        # Websites allowed to call this API (comma separated)
        origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
        self.CORS_ORIGINS: list[str] = [o.strip() for o in origins.split(",") if o.strip()]

        # Maximum AI calls allowed for one project
        self.MAX_LLM_CALLS_PER_PROJECT: int = int(os.getenv("MAX_LLM_CALLS_PER_PROJECT", "40"))


# One shared object used everywhere: from config import settings
settings = Settings()