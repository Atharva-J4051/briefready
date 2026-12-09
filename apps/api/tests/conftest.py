import os
import sys
import tempfile
from pathlib import Path

import pytest

# Make "import main", "import models" etc. work when pytest runs from apps/api
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# IMPORTANT: set these BEFORE the app is imported, so the tests use a temporary
# database file and never touch your real briefready.db.
TEST_DB_FILE = Path(tempfile.mkdtemp()) / "test_briefready.db"
ADMIN_EMAIL = "admin@test.local"
ADMIN_PASSWORD = "admin-test-pass"

os.environ["ENV"] = "dev"
os.environ["DATABASE_URL"] = "sqlite:///" + TEST_DB_FILE.as_posix()
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-sha256-signing"
os.environ["ADMIN_EMAIL"] = ADMIN_EMAIL
os.environ["ADMIN_PASSWORD"] = ADMIN_PASSWORD
os.environ["LLM_MOCK"] = "1"


@pytest.fixture(scope="session")
def client():
    """One test client for the whole run. Using 'with' starts the app (creates tables and admin)."""
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database(client):
    """After every test, remove all projects and every user except the admin."""
    yield
    from db import SessionLocal
    from models import Project, User

    with SessionLocal() as db:
        db.query(Project).delete()  # the database deletes child rows through foreign keys
        db.query(User).filter(User.email != ADMIN_EMAIL).delete()
        db.commit()


def login_headers(client, email: str, password: str) -> dict:
    """Log in and return the Authorization header."""
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture()
def admin_headers(client) -> dict:
    """Login header of the admin user."""
    return login_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture()
def other_headers(client) -> dict:
    """Login header of a second user (used to test that users cannot see each other's data)."""
    from auth import hash_password
    from db import SessionLocal
    from models import User

    with SessionLocal() as db:
        db.add(User(email="second@test.local", password_hash=hash_password("second-pass")))
        db.commit()
    return login_headers(client, "second@test.local", "second-pass")