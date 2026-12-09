from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import hash_password
from config import settings
from models import User


def seed_admin(db: Session) -> None:
    """Create the first user from ADMIN_EMAIL and ADMIN_PASSWORD, only if no user exists yet."""
    existing_user = db.scalar(select(User).limit(1))
    if existing_user is not None:
        return
    admin = User(email=settings.ADMIN_EMAIL, password_hash=hash_password(settings.ADMIN_PASSWORD))
    db.add(admin)
    db.commit()