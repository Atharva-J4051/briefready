import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from config import settings
from db import get_db
from errors import DomainError
from models import User

# auto_error=False lets us send our own 401 error instead of FastAPI's default
bearer_scheme = HTTPBearer(auto_error=False)

PBKDF2_ITERATIONS = 200000
TOKEN_HOURS = 24


def hash_password(password: str) -> str:
    """Turn a password into 'salt_hex$hash_hex'. The password itself is never stored."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return salt.hex() + "$" + digest.hex()


def verify_password(password: str, stored: str) -> bool:
    """Check a password against the stored 'salt_hex$hash_hex' text."""
    try:
        salt_hex, hash_hex = stored.split("$")
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    # compare_digest avoids leaking information through timing
    return hmac.compare_digest(digest.hex(), hash_hex)


def create_access_token(user_id: int) -> str:
    """Make a login token that stops working after 24 hours."""
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: returns the logged-in user or raises 401."""
    if credentials is None:
        raise DomainError(401, "unauthorized", "Please log in.")
    try:
        payload = jwt.decode(credentials.credentials, settings.JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise DomainError(401, "unauthorized", "Your login is invalid or has expired.")
    user = db.get(User, user_id)
    if user is None:
        raise DomainError(401, "unauthorized", "Your login is invalid or has expired.")
    return user
