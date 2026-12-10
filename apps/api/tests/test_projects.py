from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from db import SessionLocal
from models import (
    ChangeRequest,
    ClientLink,
    ConfirmationRow,
    DodItem,
    Evidence,
    Flag,
    LlmCall,
    Project,
    Question,
    Requirement,
    Revision,
    Source,
    Version,
)

PAYMENT_TERMS = {
    "advance_percent": 50,
    "milestones": [{"label": "Design", "percent": 50, "requirement_ids": []}],
    "acceptance_window_days": 7,
    "payment_due_days": 30,
    "udyam_registered": "yes",
}


def create_project(client, headers: dict, name: str = "Test site") -> dict:
    """Helper: create a project through the API and return its JSON."""
    response = client.post(
        "/projects",
        json={"name": name, "work_type": "website", "language": "en"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---------- Health and login ----------
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_login_success(client):
    from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD

    response = client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


def test_login_wrong_password(client):
    from tests.conftest import ADMIN_EMAIL

    response = client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"


def test_login_unknown_email(client):
    response = client.post("/auth/login", json={"email": "nobody@test.local", "password": "x"})
    assert response.status_code == 401


def test_no_token_returns_401(client):
    response = client.get("/projects")
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"


def test_bad_authorization_header_returns_401(client):
    response = client.get("/projects", headers={"Authorization": "Basic abc"})
    assert response.status_code == 401
    response = client.get("/projects", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401


# ---------- Projects: create, list, get, patch, delete ----------
def test_create_list_get_project(client, admin_headers):
    project = create_project(client, admin_headers)
    assert project["name"] == "Test site"
    assert project["revisions_included"] == 2
    assert project["deadline_date"] is None
    assert project["created_at"].endswith("Z")

    listing = client.get("/projects", headers=admin_headers)
    assert listing.status_code == 200
    assert [p["id"] for p in listing.json()] == [project["id"]]

    detail = client.get("/projects/" + str(project["id"]), headers=admin_headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["project"]["id"] == project["id"]
    assert body["sources"] == []
    assert body["requirements"] == []
    assert body["flags"] == []
    assert body["questions"] == []
    assert body["latest_version"] is None
    assert body["approved_version_number"] is None
    assert body["revisions"] == {"included": 2, "used": 0}
    assert body["links"] == []


def test_list_is_newest_first(client, admin_headers):
    first = create_project(client, admin_headers, "First")
    second = create_project(client, admin_headers, "Second")
    ids = [p["id"] for p in client.get("/projects", headers=admin_headers).json()]
    assert ids == [second["id"], first["id"]]


def test_patch_project(client, admin_headers):
    project = create_project(client, admin_headers)
    response = client.patch(
        "/projects/" + str(project["id"]),
        json={
            "deadline_date": "2026-12-31",
            "deadline_reason": "Shop opening",
            "deadline_fixed": True,
            "payment_terms": PAYMENT_TERMS,
            "approver_name": "Rahul Sharma",
            "revisions_included": 3,
        },
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["deadline_date"] == "2026-12-31"
    assert body["deadline_reason"] == "Shop opening"
    assert body["deadline_fixed"] is True
    assert body["approver_name"] == "Rahul Sharma"
    assert body["revisions_included"] == 3
    assert body["payment_terms"] == PAYMENT_TERMS

    # A later patch that sends only one field leaves the others alone
    response = client.patch("/projects/" + str(project["id"]), json={"name": "Renamed"}, headers=admin_headers)
    assert response.json()["name"] == "Renamed"
    assert response.json()["approver_name"] == "Rahul Sharma"

    # A deadline field can be cleared by sending null
    response = client.patch("/projects/" + str(project["id"]), json={"deadline_date": None}, headers=admin_headers)
    assert response.json()["deadline_date"] is None


def test_patch_rejects_unknown_and_empty_fields(client, admin_headers):
    project = create_project(client, admin_headers)
    url = "/projects/" + str(project["id"])
    assert client.patch(url, json={"nonsense": 1}, headers=admin_headers).status_code == 422
    assert client.patch(url, json={"name": None}, headers=admin_headers).status_code in (400, 422)


def test_delete_project(client, admin_headers):
    project = create_project(client, admin_headers)
    url = "/projects/" + str(project["id"])
    assert client.delete(url, headers=admin_headers).status_code == 204
    assert client.get(url, headers=admin_headers).status_code == 404
    assert client.get("/projects", headers=admin_headers).json() == []


def test_bin_restore_and_permanent_delete(client, admin_headers, other_headers):
    project = create_project(client, admin_headers, "Dumped project")
    pid = project["id"]
    assert project["deleted_at"] is None

    # Move to bin removes it from /projects and shows it in /projects/bin
    binned = client.post(f"/projects/{pid}/bin", headers=admin_headers)
    assert binned.status_code == 200
    assert binned.json()["deleted_at"] is not None
    assert client.get("/projects", headers=admin_headers).json() == []
    bin_items = client.get("/projects/bin", headers=admin_headers).json()
    assert [p["id"] for p in bin_items] == [pid]

    # Other users cannot see it in their bin or restore/bin it
    assert client.get("/projects/bin", headers=other_headers).json() == []
    assert client.post(f"/projects/{pid}/restore", headers=other_headers).status_code == 404
    assert client.post(f"/projects/{pid}/bin", headers=other_headers).status_code == 404

    # Restore moves it back to /projects
    restored = client.post(f"/projects/{pid}/restore", headers=admin_headers)
    assert restored.status_code == 200
    assert restored.json()["deleted_at"] is None
    assert [p["id"] for p in client.get("/projects", headers=admin_headers).json()] == [pid]
    assert client.get("/projects/bin", headers=admin_headers).json() == []

    # Dump again, then permanently delete from bin
    assert client.post(f"/projects/{pid}/bin", headers=admin_headers).status_code == 200
    assert client.delete(f"/projects/{pid}", headers=admin_headers).status_code == 204
    assert client.get("/projects/bin", headers=admin_headers).json() == []
    assert client.get(f"/projects/{pid}", headers=admin_headers).status_code == 404


# ---------- Users cannot see each other's projects ----------
def test_other_user_gets_404(client, admin_headers, other_headers):
    project = create_project(client, admin_headers)
    url = "/projects/" + str(project["id"])

    assert client.get(url, headers=other_headers).status_code == 404
    assert client.patch(url, json={"name": "Hacked"}, headers=other_headers).status_code == 404
    assert client.delete(url, headers=other_headers).status_code == 404
    assert client.get("/projects", headers=other_headers).json() == []

    # The owner still sees the untouched project
    still_there = client.get(url, headers=admin_headers)
    assert still_there.status_code == 200
    assert still_there.json()["project"]["name"] == "Test site"


# ---------- Database rules ----------
def make_requirement(project_id: int, **overrides) -> Requirement:
    values = {
        "project_id": project_id,
        "text": "Contact form",
        "scope": "undecided",
        "origin": "client_said",
        "human_approved": False,
    }
    values.update(overrides)
    return Requirement(**values)


def test_check_constraint_blocks_unapproved_ai_requirement(client, admin_headers):
    project = create_project(client, admin_headers)
    with SessionLocal() as db:
        db.add(make_requirement(project["id"], scope="included", origin="ai_inferred", human_approved=False))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # The same requirement is fine once a human has approved it
        db.add(make_requirement(project["id"], scope="included", origin="ai_inferred", human_approved=True))
        db.commit()


def test_version_cannot_be_updated(client, admin_headers):
    project = create_project(client, admin_headers)
    with SessionLocal() as db:
        version = Version(project_id=project["id"], number=1, snapshot={"a": 1}, sha256="a" * 64)
        db.add(version)
        db.commit()

        version.sha256 = "b" * 64
        with pytest.raises(RuntimeError):
            db.commit()
        db.rollback()


def test_deleting_project_deletes_child_rows(client, admin_headers):
    project = create_project(client, admin_headers)
    project_id = project["id"]

    # Build one row in every table that belongs to a project
    with SessionLocal() as db:
        source = Source(project_id=project_id, kind="text", raw_text="hi", redacted_text="hi", canonical_text="hi")
        requirement = make_requirement(project_id)
        db.add_all([source, requirement])
        db.flush()

        version = Version(project_id=project_id, number=1, snapshot={}, sha256="c" * 64)
        db.add(version)
        db.flush()

        link = ClientLink(
            project_id=project_id,
            kind="confirm",
            token_hash="d" * 64,
            version_id=version.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=14),
        )
        db.add(link)
        db.flush()

        db.add_all(
            [
                Evidence(requirement_id=requirement.id, source_id=source.id, quote="hi", match_type="exact"),
                DodItem(requirement_id=requirement.id, criterion="Works"),
                Flag(project_id=project_id, kind="missing", topic_id="pages", reason="Missing", severity="high"),
                Question(
                    project_id=project_id,
                    topic_id="pages",
                    topic_label="Pages",
                    text={"en": "How many?", "hinglish": "Kitne?"},
                    why_it_matters={"en": "Price", "hinglish": "Price"},
                ),
                ConfirmationRow(version_id=version.id, link_id=link.id, confirmed_by_name="Client", is_approver=True),
                ChangeRequest(project_id=project_id, source_id=source.id, ask_text="More", label="new"),
                Revision(project_id=project_id, round_number=1, note="Round 1"),
                LlmCall(project_id=project_id, prompt_name="analyse", prompt_version="v1", model="test"),
            ]
        )
        db.commit()

    tables = [
        Source, Requirement, Evidence, DodItem, Flag, Question, Version,
        ClientLink, ConfirmationRow, ChangeRequest, Revision, LlmCall,
    ]

    def count_rows(model) -> int:
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(model))

    # Before deleting, every table has exactly one row
    for model in tables:
        assert count_rows(model) == 1, model.__name__

    response = client.delete("/projects/" + str(project_id), headers=admin_headers)
    assert response.status_code == 204

    # After deleting, every table is empty
    for model in tables:
        assert count_rows(model) == 0, model.__name__
    with SessionLocal() as db:
        assert db.get(Project, project_id) is None