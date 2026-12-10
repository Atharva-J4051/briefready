import importlib
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from db import SessionLocal, init_db
from errors import register_error_handlers
from schemas import HealthOut
from seed import seed_admin

# Every router file the app may have. Files that are not written yet are skipped.
ROUTER_MODULES = [
    "auth",
    "projects",
    "sources",
    "analysis",
    "requirements",
    "questions",
    "client",
    "client_confirm",
    "dod",
    "versions",
    "changes",
]

_db_init_lock = threading.Lock()
_db_initialized = False


def ensure_db_ready() -> None:
    """Create tables and seed the admin user once per process."""
    global _db_initialized
    if _db_initialized:
        return
    with _db_init_lock:
        if _db_initialized:
            return
        init_db()
        with SessionLocal() as db:
            seed_admin(db)
        _db_initialized = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the app starts: create tables and the admin user."""
    ensure_db_ready()
    yield


app = FastAPI(title="BriefReady API", lifespan=lifespan)


@app.middleware("http")
async def init_db_middleware(request: Request, call_next):
    ensure_db_ready()
    return await call_next(request)

# Allow the website (for example http://localhost:3000) to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_error_handlers(app)


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Simple check that the server is running."""
    return HealthOut(status="ok")


# Add every router that exists
for module_name in ROUTER_MODULES:
    full_name = "routers." + module_name
    try:
        module = importlib.import_module(full_name)
    except ModuleNotFoundError as error:
        # Skip only when this router file itself does not exist yet.
        # A missing package inside a router is a real bug and must be shown.
        if error.name == full_name:
            continue
        raise
    app.include_router(module.router)