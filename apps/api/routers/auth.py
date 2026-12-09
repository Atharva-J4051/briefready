from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth import create_access_token, verify_password
from db import get_db
from errors import DomainError
from models import User
from schemas import LoginRequest, TokenOut

router = APIRouter()


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenOut:
    """Check email and password. Give back a login token."""
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    # Same error for "no such user" and "wrong password", so nobody can probe emails
    if user is None or not verify_password(body.password, user.password_hash):
        raise DomainError(401, "unauthorized", "Wrong email or password.")
    return TokenOut(access_token=create_access_token(user.id), token_type="bearer")