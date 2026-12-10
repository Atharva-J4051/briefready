from typing import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import settings

# SQLite needs two special settings; other databases (PostgreSQL) do not
is_sqlite = settings.DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

# The engine is the connection to the database
engine = create_engine(settings.DATABASE_URL, connect_args=connect_args)

if is_sqlite:

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
        """SQLite ignores foreign keys unless we switch them on for every connection."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# A session is one conversation with the database
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Every table class in models.py inherits from this."""


def get_db() -> Iterator[Session]:
    """FastAPI dependency: gives each request its own session and closes it after."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all tables that do not exist yet."""
    import models  # noqa: F401  (importing registers the tables on Base)

    Base.metadata.create_all(bind=engine)
    # Add columns introduced after initial table creation on existing databases.
    cols = {col["name"] for col in inspect(engine).get_columns("projects")}
    if "deleted_at" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE projects ADD COLUMN deleted_at TIMESTAMP"))