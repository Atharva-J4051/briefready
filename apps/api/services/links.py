import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_db
from errors import DomainError
from models import ClientLink

# Rate limit from rule R11: 60 requests per 60 seconds for each (IP, link)
RATE_LIMIT = 60
RATE_WINDOW_SECONDS = 60

# In-memory record of recent request times, per (client IP, token hash)
_recent_requests: dict[tuple[str, str], deque] = defaultdict(deque)


def hash_token(token: str) -> str:
    """SHA-256 of the token as lowercase hex. Only this hash is ever stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_link(
    db: Session, project_id: int, kind: str, version_id: int | None, days: int
) -> tuple[ClientLink, str]:
    """Make a new client link. Returns (link row, plain token).

    The plain token is returned only here and is never stored. The caller commits.
    """
    token = secrets.token_urlsafe(32)
    link = ClientLink(
        project_id=project_id,
        kind=kind,
        token_hash=hash_token(token),
        version_id=version_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=days),
        revoked=False,
    )
    db.add(link)
    db.flush()  # gives the link its id and created_at
    return link, token


def get_link_or_error(db: Session, token: str) -> ClientLink:
    """Find a link by its token, or raise 404 (unknown), 410 (revoked) or 410 (expired)."""
    link = db.scalar(select(ClientLink).where(ClientLink.token_hash == hash_token(token)))
    if link is None:
        raise DomainError(404, "not_found", "This link was not found.")
    if link.revoked:
        raise DomainError(410, "link_revoked", "This link was cancelled. Please ask for a new one.")
    expires_at = link.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise DomainError(410, "link_expired", "This link has expired. Please ask for a new one.")
    return link


def check_rate_limit(client_ip: str, token_hash: str) -> None:
    """Allow 60 requests per 60 seconds for each (IP, link), then raise 429."""
    now = time.monotonic()

    # Keep memory small: drop old, empty records now and then
    if len(_recent_requests) > 5000:
        for key in [k for k, q in _recent_requests.items() if not q or now - q[-1] >= RATE_WINDOW_SECONDS]:
            del _recent_requests[key]

    bucket = _recent_requests[(client_ip, token_hash)]
    while bucket and now - bucket[0] >= RATE_WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT:
        raise DomainError(429, "rate_limited", "Too many requests. Please wait a minute and try again.")
    bucket.append(now)


def reset_rate_limits() -> None:
    """Forget all counters (used by tests)."""
    _recent_requests.clear()


def client_link_guard(request: Request, token: str, db: Session = Depends(get_db)) -> ClientLink:
    """FastAPI dependency for every /c/{token} route: rate limit first, then check the link."""
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip, hash_token(token))
    return get_link_or_error(db, token)