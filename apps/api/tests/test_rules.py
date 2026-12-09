import pytest

from db import SessionLocal
from errors import DomainError
from models import Evidence, Flag, Requirement
from services.rules import has_trusted_evidence, validate_requirement_state


# ---------- Helpers ----------
def make_project(client, headers: dict) -> int:
    response = client.post(
        "/projects", json={"name": "Rules site", "work_type": "website", "language": "en"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_ai_requirement(project_id: int) -> int:
    """Insert an AI-guessed requirement straight into the database."""
    with SessionLocal() as db:
        requirement = Requirement(project_id=project_id, text="AI guess", origin="ai_inferred")
        db.add(requirement)
        db.commit()
        return requirement.id


def add_flag(project_id: int) -> int:
    with SessionLocal() as db:
        flag = Flag(project_id=project_id, kind="missing", topic_id="pages", reason="Missing", severity="high")
        db.add(flag)
        db.commit()
        return flag.id


def patch_requirement(client, headers: dict, project_id: int, requirement_id: int, body: dict):
    url = "/projects/" + str(project_id) + "/requirements/" + str(requirement_id)
    return client.patch(url, json=body, headers=headers)


def get_requirement(client, headers: dict, project_id: int, requirement_id: int) -> dict:
    detail = client.get("/projects/" + str(project_id), headers=headers).json()
    return next(r for r in detail["requirements"] if r["id"] == requirement_id)


# ---------- Unit tests: validate_requirement_state ----------
def raises_domain_error(requirement: Requirement) -> DomainError:
    with pytest.raises(DomainError) as info:
        validate_requirement_state(requirement)
    return info.value


def test_unapproved_ai_item_cannot_be_included():
    error = raises_domain_error(Requirement(scope="included", origin="ai_inferred", human_approved=False))
    assert error.status_code == 409
    assert error.code == "ai_inferred_not_approved"


def test_approval_needs_a_note():
    for note in (None, "", "   "):
        error = raises_domain_error(Requirement(scope="undecided", origin="ai_inferred", human_approved=True, approval_note=note))
        assert error.status_code == 422
        assert error.code == "approval_note_required"


def test_approved_ai_item_with_note_can_be_included():
    requirement = Requirement(scope="included", origin="ai_inferred", human_approved=True, approval_note="Client agreed on call")
    validate_requirement_state(requirement)  # must not raise


def test_confirmation_needs_a_note():
    for note in (None, "", "  "):
        error = raises_domain_error(
            Requirement(scope="undecided", origin="client_said", confirmation="confirmed", confirmation_note=note)
        )
        assert error.status_code == 422
        assert error.code == "confirmation_note_required"
    ok = Requirement(scope="undecided", origin="client_said", confirmation="confirmed", confirmation_note="Said on call")
    validate_requirement_state(ok)


def test_client_said_and_user_added_items_can_be_included_freely():
    for origin in ("client_said", "user_added"):
        validate_requirement_state(Requirement(scope="included", origin=origin, human_approved=False))


# ---------- Unit tests: has_trusted_evidence ----------
def test_has_trusted_evidence():
    def with_evidence(*match_types: str) -> Requirement:
        return Requirement(evidence=[Evidence(match_type=m, quote="q") for m in match_types])

    assert has_trusted_evidence(with_evidence("exact")) is True
    assert has_trusted_evidence(with_evidence("approximate")) is True
    assert has_trusted_evidence(with_evidence("unverified", "exact")) is True
    assert has_trusted_evidence(with_evidence("unverified")) is False
    assert has_trusted_evidence(with_evidence()) is False


# ---------- Route tests: create requirement ----------
def test_create_requirement(client, admin_headers):
    project_id = make_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/requirements",
        json={"text": "  Contact form  ", "priority": "must"},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["text"] == "Contact form"
    assert body["priority"] == "must"
    assert body["origin"] == "user_added"
    assert body["scope"] == "undecided"
    assert body["confirmation"] == "not_confirmed"
    assert body["human_approved"] is False
    assert body["evidence"] == []
    assert body["dod_items"] == []


def test_create_requirement_rejects_empty_text(client, admin_headers):
    project_id = make_project(client, admin_headers)
    url = "/projects/" + str(project_id) + "/requirements"
    assert client.post(url, json={"text": ""}, headers=admin_headers).status_code == 422
    assert client.post(url, json={"text": "   "}, headers=admin_headers).status_code == 400


# ---------- Route tests: rule R1 ----------
def test_user_added_requirement_can_be_included_without_approval(client, admin_headers):
    project_id = make_project(client, admin_headers)
    created = client.post(
        "/projects/" + str(project_id) + "/requirements", json={"text": "Logo"}, headers=admin_headers
    ).json()
    response = patch_requirement(client, admin_headers, project_id, created["id"], {"scope": "included"})
    assert response.status_code == 200
    assert response.json()["scope"] == "included"


def test_ai_item_cannot_be_included_without_approval(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)

    response = patch_requirement(client, admin_headers, project_id, requirement_id, {"scope": "included"})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ai_inferred_not_approved"
    # The bad edit was not saved
    assert get_requirement(client, admin_headers, project_id, requirement_id)["scope"] == "undecided"


def test_approval_without_note_gives_422(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)

    response = patch_requirement(client, admin_headers, project_id, requirement_id, {"human_approved": True})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "approval_note_required"
    assert get_requirement(client, admin_headers, project_id, requirement_id)["human_approved"] is False


def test_approval_with_note_then_include_succeeds(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)

    approved = patch_requirement(
        client, admin_headers, project_id, requirement_id, {"human_approved": True, "approval_note": "Client agreed"}
    )
    assert approved.status_code == 200
    assert approved.json()["human_approved"] is True
    assert approved.json()["approval_note"] == "Client agreed"

    included = patch_requirement(client, admin_headers, project_id, requirement_id, {"scope": "included"})
    assert included.status_code == 200
    assert included.json()["scope"] == "included"
    assert included.json()["origin"] == "ai_inferred"  # origin never changes


def test_approve_and_include_in_one_edit(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    response = patch_requirement(
        client,
        admin_headers,
        project_id,
        requirement_id,
        {"scope": "included", "human_approved": True, "approval_note": "Checked with client"},
    )
    assert response.status_code == 200, response.text


def test_withdrawing_approval_is_blocked_while_included(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    patch_requirement(
        client,
        admin_headers,
        project_id,
        requirement_id,
        {"scope": "included", "human_approved": True, "approval_note": "Checked with client"},
    )

    response = patch_requirement(client, admin_headers, project_id, requirement_id, {"human_approved": False})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "ai_inferred_not_approved"
    saved = get_requirement(client, admin_headers, project_id, requirement_id)
    assert saved["human_approved"] is True
    assert saved["scope"] == "included"


def test_withdrawing_approval_and_excluding_in_one_edit_is_allowed(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    patch_requirement(
        client,
        admin_headers,
        project_id,
        requirement_id,
        {"scope": "included", "human_approved": True, "approval_note": "Checked with client"},
    )
    response = patch_requirement(
        client, admin_headers, project_id, requirement_id, {"scope": "excluded", "human_approved": False}
    )
    assert response.status_code == 200, response.text
    assert response.json()["scope"] == "excluded"
    assert response.json()["human_approved"] is False


def test_confirmation_needs_a_note_on_the_route(client, admin_headers):
    project_id = make_project(client, admin_headers)
    created = client.post(
        "/projects/" + str(project_id) + "/requirements", json={"text": "Footer"}, headers=admin_headers
    ).json()

    refused = patch_requirement(client, admin_headers, project_id, created["id"], {"confirmation": "confirmed"})
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "confirmation_note_required"

    accepted = patch_requirement(
        client,
        admin_headers,
        project_id,
        created["id"],
        {"confirmation": "confirmed", "confirmation_note": "Client said yes on call"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["confirmation"] == "confirmed"


def test_origin_cannot_be_edited_and_unknown_fields_are_refused(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    response = patch_requirement(client, admin_headers, project_id, requirement_id, {"origin": "client_said"})
    assert response.status_code == 422
    assert get_requirement(client, admin_headers, project_id, requirement_id)["origin"] == "ai_inferred"


def test_null_for_required_fields_is_refused(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    response = patch_requirement(client, admin_headers, project_id, requirement_id, {"scope": None})
    assert response.status_code == 400


# ---------- Route tests: access ----------
def test_other_user_gets_404_for_requirements(client, admin_headers, other_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)

    created = client.post(
        "/projects/" + str(project_id) + "/requirements", json={"text": "Hack"}, headers=other_headers
    )
    assert created.status_code == 404
    patched = patch_requirement(client, other_headers, project_id, requirement_id, {"scope": "excluded"})
    assert patched.status_code == 404
    assert get_requirement(client, admin_headers, project_id, requirement_id)["scope"] == "undecided"


def test_requirement_of_another_project_gives_404(client, admin_headers):
    project_one = make_project(client, admin_headers)
    project_two = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_one)
    response = patch_requirement(client, admin_headers, project_two, requirement_id, {"scope": "excluded"})
    assert response.status_code == 404


def test_requirement_routes_need_login(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_ai_requirement(project_id)
    assert client.post("/projects/" + str(project_id) + "/requirements", json={"text": "x"}).status_code == 401
    url = "/projects/" + str(project_id) + "/requirements/" + str(requirement_id)
    assert client.patch(url, json={"scope": "excluded"}).status_code == 401


# ---------- Route tests: flags ----------
def test_flag_can_be_resolved_and_reopened(client, admin_headers):
    project_id = make_project(client, admin_headers)
    flag_id = add_flag(project_id)
    url = "/projects/" + str(project_id) + "/flags/" + str(flag_id)

    resolved = client.patch(url, json={"status": "resolved"}, headers=admin_headers)
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"

    reopened = client.patch(url, json={"status": "open"}, headers=admin_headers)
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"

    assert client.patch(url, json={"status": "bogus"}, headers=admin_headers).status_code == 422


def test_flag_access_rules(client, admin_headers, other_headers):
    project_one = make_project(client, admin_headers)
    project_two = make_project(client, admin_headers)
    flag_id = add_flag(project_one)

    other_user = client.patch(
        "/projects/" + str(project_one) + "/flags/" + str(flag_id), json={"status": "resolved"}, headers=other_headers
    )
    assert other_user.status_code == 404
    wrong_project = client.patch(
        "/projects/" + str(project_two) + "/flags/" + str(flag_id), json={"status": "resolved"}, headers=admin_headers
    )
    assert wrong_project.status_code == 404
    no_login = client.patch("/projects/" + str(project_one) + "/flags/" + str(flag_id), json={"status": "resolved"})
    assert no_login.status_code == 401