import pytest
from sqlalchemy import select, update

from db import SessionLocal
from models import ConfirmationRow, DodItem, Flag, Requirement, Version
from services.links import create_link, reset_rate_limits
from services.versions import compute_sha256


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Every test starts with empty rate-limit counters."""
    reset_rate_limits()
    yield


# ---------- Helpers ----------
def make_project(client, headers: dict) -> int:
    response = client.post(
        "/projects", json={"name": "Client site", "work_type": "website", "language": "en"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def fill_project(client, headers: dict, project_id: int, deadline: bool = True, approver: bool = True) -> None:
    body = {}
    if deadline:
        body.update(
            {"deadline_date": "2026-12-31", "deadline_reason": "Shop launch", "deadline_fixed": True}
        )
    if approver:
        body["approver_name"] = "Rahul Sharma"
    if body:
        response = client.patch("/projects/" + str(project_id), json=body, headers=headers)
        assert response.status_code == 200, response.text


def add_included(
    client, headers: dict, project_id: int, text: str = "Home page with the shop logo", dod: str = "none"
) -> int:
    """Add an Included requirement. dod is 'none', 'unconfirmed' or 'confirmed'. Returns its id."""
    created = client.post("/projects/" + str(project_id) + "/requirements", json={"text": text}, headers=headers)
    assert created.status_code == 201, created.text
    requirement_id = created.json()["id"]

    scoped = client.patch(
        "/projects/" + str(project_id) + "/requirements/" + str(requirement_id),
        json={"scope": "included"},
        headers=headers,
    )
    assert scoped.status_code == 200, scoped.text

    if dod in ("unconfirmed", "confirmed"):
        # The DoD routes are not built yet, so the "done" check is inserted directly
        with SessionLocal() as db:
            db.add(
                DodItem(
                    requirement_id=requirement_id,
                    criterion="The logo shows at the top of the page",
                    how_to_test="Open the page and look",
                    measurable=True,
                    needs_input=False,
                    confirmed=(dod == "confirmed"),
                )
            )
            db.commit()
    return requirement_id


def ready_project(client, headers: dict) -> int:
    """A project that passes the gate."""
    project_id = make_project(client, headers)
    fill_project(client, headers, project_id)
    add_included(client, headers, project_id, dod="confirmed")
    return project_id


def finalise(client, headers: dict, project_id: int):
    return client.post("/projects/" + str(project_id) + "/finalise", headers=headers)


def gate_failures(response) -> list[dict]:
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "gate_failed"
    return detail["failures"]


def stored_version(project_id: int, number: int) -> Version:
    with SessionLocal() as db:
        version = db.scalar(select(Version).where(Version.project_id == project_id, Version.number == number))
        db.expunge(version)
        return version


# ---------- The gate: one test per failure code (rule R5) ----------
def test_gate_nothing_included(client, admin_headers):
    project_id = make_project(client, admin_headers)
    fill_project(client, admin_headers, project_id)
    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["nothing_included"]
    assert failures[0]["target_type"] == "project"
    assert failures[0]["target_id"] is None


def test_gate_critical_missing_open(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    with SessionLocal() as db:
        flag = Flag(
            project_id=project_id, kind="missing", topic_id="deadline", reason="No deadline", severity="high", status="open"
        )
        db.add(flag)
        db.commit()
        flag_id = flag.id

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["critical_missing_open"]
    assert failures[0]["target_type"] == "flag"
    assert failures[0]["target_id"] == flag_id


def test_gate_included_not_trusted(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    # Pretend the client said it, but give no evidence row
    with SessionLocal() as db:
        db.execute(update(Requirement).where(Requirement.project_id == project_id).values(origin="client_said"))
        db.commit()

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["included_not_trusted"]
    assert failures[0]["target_type"] == "requirement"
    assert failures[0]["target_id"] is not None


def test_gate_included_without_dod(client, admin_headers):
    project_id = make_project(client, admin_headers)
    fill_project(client, admin_headers, project_id)
    requirement_id = add_included(client, admin_headers, project_id, dod="none")

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["included_without_dod"]
    assert failures[0]["target_type"] == "requirement"
    assert failures[0]["target_id"] == requirement_id


def test_gate_dod_unconfirmed(client, admin_headers):
    project_id = make_project(client, admin_headers)
    fill_project(client, admin_headers, project_id)
    add_included(client, admin_headers, project_id, dod="unconfirmed")

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["dod_unconfirmed"]
    assert failures[0]["target_type"] == "dod"
    assert failures[0]["target_id"] is not None


def test_gate_deadline_incomplete(client, admin_headers):
    project_id = make_project(client, admin_headers)
    fill_project(client, admin_headers, project_id, deadline=False)
    add_included(client, admin_headers, project_id, dod="confirmed")

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["deadline_incomplete"]
    assert failures[0]["target_type"] == "project"


def test_gate_approver_missing(client, admin_headers):
    project_id = make_project(client, admin_headers)
    fill_project(client, admin_headers, project_id, approver=False)
    add_included(client, admin_headers, project_id, dod="confirmed")

    failures = gate_failures(finalise(client, admin_headers, project_id))
    assert [f["code"] for f in failures] == ["approver_missing"]
    assert failures[0]["target_type"] == "project"


def test_failed_gate_creates_no_version(client, admin_headers):
    project_id = make_project(client, admin_headers)
    assert finalise(client, admin_headers, project_id).status_code == 422
    assert client.get("/projects/" + str(project_id) + "/versions", headers=admin_headers).json() == []


# ---------- Success path (rules R5, R6) ----------
def test_finalise_creates_version_1_with_a_correct_hash(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    response = finalise(client, admin_headers, project_id)
    assert response.status_code == 201, response.text
    body = response.json()

    assert set(body.keys()) == {"version", "snapshot", "brief_markdown", "warnings", "confirm_link"}
    assert body["version"]["number"] == 1
    assert body["version"]["confirmations"] == []
    assert body["snapshot"]["schema_version"] == 1
    assert body["snapshot"]["project"]["approver_name"] == "Rahul Sharma"
    assert body["snapshot"]["included"][0]["text"] == "Home page with the shop logo"
    assert body["snapshot"]["included"][0]["dod"][0]["criterion"] == "The logo shows at the top of the page"

    # The stored hash equals the hash of the stored snapshot
    version = stored_version(project_id, 1)
    assert version.sha256 == body["version"]["sha256"]
    assert compute_sha256(version.snapshot) == version.sha256
    assert len(version.sha256) == 64

    # The written brief has the version, the hash and the disclaimer
    markdown = body["brief_markdown"]
    assert "Version 1" in markdown
    assert version.sha256 in markdown
    assert "It is not a legal e-signature" in markdown

    # The confirm link
    link = body["confirm_link"]
    assert link["kind"] == "confirm"
    assert link["url_path"] == "/c/" + link["token"]
    assert len(link["token"]) >= 32

    # No payment terms were written, so there is a warning but no block
    assert "payment_terms_empty" in [warning["code"] for warning in body["warnings"]]


def test_udyam_warning_does_not_block(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    terms = {
        "advance_percent": 50,
        "milestones": [],
        "acceptance_window_days": 7,
        "payment_due_days": 60,
        "udyam_registered": "yes",
    }
    patched = client.patch("/projects/" + str(project_id), json={"payment_terms": terms}, headers=admin_headers)
    assert patched.status_code == 200, patched.text

    response = finalise(client, admin_headers, project_id)
    assert response.status_code == 201, response.text
    codes = [warning["code"] for warning in response.json()["warnings"]]
    assert "udyam_due_days_over_45" in codes
    assert "payment_terms_empty" not in codes
    assert "Payment due within (days): 60" in response.json()["brief_markdown"]


def test_editing_after_finalise_does_not_change_version_1(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    first = finalise(client, admin_headers, project_id).json()
    requirement_id = first["snapshot"]["included"][0]["requirement_id"]

    edit = client.patch(
        "/projects/" + str(project_id) + "/requirements/" + str(requirement_id),
        json={"text": "Changed after freezing"},
        headers=admin_headers,
    )
    assert edit.status_code == 200, edit.text

    detail = client.get("/projects/" + str(project_id) + "/versions/1", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["snapshot"]["included"][0]["text"] == "Home page with the shop logo"
    assert detail.json()["version"]["sha256"] == first["version"]["sha256"]
    version = stored_version(project_id, 1)
    assert compute_sha256(version.snapshot) == first["version"]["sha256"]


def test_second_finalise_makes_version_2_and_supersedes_the_first_link(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    first = finalise(client, admin_headers, project_id).json()
    second = finalise(client, admin_headers, project_id)
    assert second.status_code == 201, second.text
    second = second.json()
    assert second["version"]["number"] == 2

    old_url = "/c/" + first["confirm_link"]["token"]
    response = client.get(old_url + "/confirmation")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "version_superseded"
    posted = client.post(old_url + "/confirm", json={"name": "Priya", "is_approver": True})
    assert posted.status_code == 409
    assert posted.json()["detail"]["code"] == "version_superseded"

    assert client.get("/c/" + second["confirm_link"]["token"] + "/confirmation").status_code == 200


def test_version_routes_and_access_rules(client, admin_headers, other_headers):
    project_id = ready_project(client, admin_headers)
    finalise(client, admin_headers, project_id)
    finalise(client, admin_headers, project_id)
    base = "/projects/" + str(project_id)

    listing = client.get(base + "/versions", headers=admin_headers).json()
    assert [version["number"] for version in listing] == [2, 1]  # newest first

    detail = client.get(base + "/versions/1", headers=admin_headers).json()
    assert set(detail.keys()) == {"version", "snapshot", "brief_markdown"}
    assert client.get(base + "/versions/99", headers=admin_headers).status_code == 404

    assert client.post(base + "/finalise", headers=other_headers).status_code == 404
    assert client.get(base + "/versions", headers=other_headers).status_code == 404
    assert client.get(base + "/versions/1", headers=other_headers).status_code == 404
    assert client.post(base + "/finalise").status_code == 401
    assert client.get(base + "/versions").status_code == 401


# ---------- Client confirmation (rule R7) ----------
def test_confirmation_view_before_anyone_confirms(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    token = finalise(client, admin_headers, project_id).json()["confirm_link"]["token"]

    response = client.get("/c/" + token + "/confirmation")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body.keys()) == {"version_number", "sha256", "approver_name", "snapshot", "status", "disclaimer"}
    assert body["version_number"] == 1
    assert body["approver_name"] == "Rahul Sharma"
    assert body["status"] == "pending"
    assert body["disclaimer"] == (
        "This is a dated record of what both sides agreed. "
        "It is not a legal e-signature, and it does not calculate tax or interest."
    )


def test_approver_confirmation(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    result = finalise(client, admin_headers, project_id).json()
    token = result["confirm_link"]["token"]

    response = client.post(
        "/c/" + token + "/confirm",
        json={"name": "  Rahul Sharma  ", "is_approver": True},
        headers={"User-Agent": "TestAgent/1.0"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "confirmed"
    assert body["version_number"] == 1
    assert body["sha256"] == result["version"]["sha256"]
    assert body["confirmed_at"].endswith("Z") or "+00:00" in body["confirmed_at"]

    # The row stores the name (trimmed), the approver flag and the browser
    with SessionLocal() as db:
        row = db.scalar(select(ConfirmationRow))
        assert row.confirmed_by_name == "Rahul Sharma"
        assert row.is_approver is True
        assert row.user_agent == "TestAgent/1.0"

    # The client page now shows confirmed
    assert client.get("/c/" + token + "/confirmation").json()["status"] == "confirmed"

    # Included requirements are confirmed, with the note
    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    assert detail["approved_version_number"] == 1
    included = [r for r in detail["requirements"] if r["scope"] == "included"]
    assert included
    for requirement in included:
        assert requirement["confirmation"] == "confirmed"
        assert requirement["confirmation_note"] == "Confirmed by client in version 1"
    assert detail["latest_version"]["confirmations"][0]["status"] == "confirmed"


def test_non_approver_confirmation_does_not_approve(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    token = finalise(client, admin_headers, project_id).json()["confirm_link"]["token"]

    response = client.post("/c/" + token + "/confirm", json={"name": "Assistant Amit", "is_approver": False})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "confirmed_by_someone_else_awaiting_approver"
    assert client.get("/c/" + token + "/confirmation").json()["status"] == (
        "confirmed_by_someone_else_awaiting_approver"
    )

    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    assert detail["approved_version_number"] is None
    for requirement in detail["requirements"]:
        assert requirement["confirmation"] == "not_confirmed"

    # Later, the approver confirms and the status becomes confirmed
    approver = client.post("/c/" + token + "/confirm", json={"name": "Rahul Sharma", "is_approver": True})
    assert approver.json()["status"] == "confirmed"
    assert client.get("/c/" + token + "/confirmation").json()["status"] == "confirmed"


def test_confirm_name_rules(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    token = finalise(client, admin_headers, project_id).json()["confirm_link"]["token"]
    url = "/c/" + token + "/confirm"

    assert client.post(url, json={"name": "", "is_approver": True}).status_code == 422
    assert client.post(url, json={"name": "a" * 101, "is_approver": True}).status_code == 422
    assert client.post(url, json={"is_approver": True}).status_code == 422
    assert client.post(url, json={"name": "Priya"}).status_code == 422
    assert client.post(url, json={"name": "a" * 100, "is_approver": False}).status_code == 200


def test_confirm_unknown_and_expired_links(client):
    assert client.get("/c/no-such-token/confirmation").status_code == 404
    assert client.post("/c/no-such-token/confirm", json={"name": "Priya", "is_approver": True}).status_code == 404


# ---------- Link kinds ----------
def test_confirm_link_cannot_call_the_questions_routes(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    token = finalise(client, admin_headers, project_id).json()["confirm_link"]["token"]

    assert client.get("/c/" + token + "/questions").status_code == 400
    answer = client.post("/c/" + token + "/answers", json={"question_id": 1, "answer_kind": "not_sure"})
    assert answer.status_code == 400


def test_questions_link_cannot_confirm(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    finalise(client, admin_headers, project_id)
    with SessionLocal() as db:
        _, questions_token = create_link(db, project_id, "questions", None, 7)
        db.commit()

    assert client.get("/c/" + questions_token + "/confirmation").status_code == 400
    posted = client.post("/c/" + questions_token + "/confirm", json={"name": "Priya", "is_approver": True})
    assert posted.status_code == 400
    with SessionLocal() as db:
        assert db.scalar(select(ConfirmationRow)) is None


# ---------- Versions can never change ----------
def test_changing_a_version_through_the_orm_raises(client, admin_headers):
    project_id = ready_project(client, admin_headers)
    finalise(client, admin_headers, project_id)

    with SessionLocal() as db:
        version = db.scalar(select(Version).where(Version.project_id == project_id))
        version.sha256 = "0" * 64
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()

    assert len(stored_version(project_id, 1).sha256) == 64
    assert stored_version(project_id, 1).sha256 != "0" * 64