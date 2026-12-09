import pytest
from sqlalchemy import select

from db import SessionLocal
from models import ChangeRequest, DodItem, Source
from pipeline.types import ChangeAskOut
from services.links import reset_rate_limits

MESSAGE = "Hi! Please also add a blog section to the site. And make the logo a bit bigger."
QUOTE = "Please also add a blog section to the site"


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    reset_rate_limits()
    yield


# ---------- Helpers ----------
def make_project(client, headers: dict) -> int:
    response = client.post(
        "/projects", json={"name": "Client site", "work_type": "website", "language": "en"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def finalised_project(client, headers: dict) -> tuple[int, int, str]:
    """A finalised project. Returns (project_id, requirement_id, confirm_token). Nobody has confirmed yet."""
    project_id = make_project(client, headers)
    patched = client.patch(
        "/projects/" + str(project_id),
        json={
            "deadline_date": "2026-12-31",
            "deadline_reason": "Shop launch",
            "deadline_fixed": True,
            "approver_name": "Rahul Sharma",
        },
        headers=headers,
    )
    assert patched.status_code == 200, patched.text

    created = client.post(
        "/projects/" + str(project_id) + "/requirements", json={"text": "Home page with the shop logo"}, headers=headers
    )
    requirement_id = created.json()["id"]
    scoped = client.patch(
        "/projects/" + str(project_id) + "/requirements/" + str(requirement_id),
        json={"scope": "included"},
        headers=headers,
    )
    assert scoped.status_code == 200, scoped.text
    with SessionLocal() as db:
        db.add(
            DodItem(
                requirement_id=requirement_id,
                criterion="The logo shows at the top of the page",
                how_to_test="Open the page and look",
                measurable=True,
                needs_input=False,
                confirmed=True,
            )
        )
        db.commit()

    done = client.post("/projects/" + str(project_id) + "/finalise", headers=headers)
    assert done.status_code == 201, done.text
    return project_id, requirement_id, done.json()["confirm_link"]["token"]


def approved_project(client, headers: dict) -> tuple[int, int]:
    """A project whose version 1 was confirmed by the approver. Returns (project_id, requirement_id)."""
    project_id, requirement_id, token = finalised_project(client, headers)
    confirmed = client.post("/c/" + token + "/confirm", json={"name": "Rahul Sharma", "is_approver": True})
    assert confirmed.status_code == 200, confirmed.text
    return project_id, requirement_id


def make_asks(requirement_id: int, quote: str | None = QUOTE) -> list[ChangeAskOut]:
    return [
        ChangeAskOut(
            ask_text="Add a blog section to the site",
            label="new",
            matched_requirement_id=None,
            reason="This is not in the approved brief.",
            quote=quote,
            reply_draft="Happy to add it as a paid change.",
        ),
        ChangeAskOut(
            ask_text="Make the logo bigger",
            label="in_scope",
            matched_requirement_id=requirement_id,
            reason="This is covered by the home page.",
            quote=None,
            reply_draft="This is already covered.",
        ),
    ]


def use_fake_check(monkeypatch, asks: list[ChangeAskOut] | None = None, fail: bool = False) -> list[dict]:
    """Replace the AI step. Returns a list that records every call."""
    calls: list[dict] = []

    def fake(message_text, approved_items, recent_context, language, project_id=None):
        calls.append(
            {
                "message_text": message_text,
                "approved_items": approved_items,
                "recent_context": recent_context,
                "language": language,
                "project_id": project_id,
            }
        )
        if fail:
            raise RuntimeError("AI is down")
        return list(asks or [])

    monkeypatch.setattr("routers.changes.check_change", fake)
    return calls


def check(client, headers: dict, project_id: int, message: str = MESSAGE, **extra):
    body = {"message_text": message}
    body.update(extra)
    return client.post("/projects/" + str(project_id) + "/changes/check", json=body, headers=headers)


def change_sources(project_id: int) -> int:
    with SessionLocal() as db:
        sources = db.scalars(select(Source).where(Source.project_id == project_id, Source.kind == "change_message"))
        return len(list(sources))


def change_rows(project_id: int) -> int:
    with SessionLocal() as db:
        return len(list(db.scalars(select(ChangeRequest).where(ChangeRequest.project_id == project_id))))


# ---------- Checking a message (rules R8, R9, R12, R13) ----------
def test_check_without_any_version_gives_409(client, admin_headers, monkeypatch):
    calls = use_fake_check(monkeypatch)
    project_id = make_project(client, admin_headers)
    response = check(client, admin_headers, project_id)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_confirmed_version"
    assert calls == []


def test_check_with_only_a_non_approver_confirmation_gives_409(client, admin_headers, monkeypatch):
    calls = use_fake_check(monkeypatch)
    project_id, _, token = finalised_project(client, admin_headers)

    # Finalised but nobody confirmed
    assert check(client, admin_headers, project_id).status_code == 409

    # Someone else confirmed, but not the approver
    client.post("/c/" + token + "/confirm", json={"name": "Assistant Amit", "is_approver": False})
    response = check(client, admin_headers, project_id)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_confirmed_version"
    assert calls == []
    assert change_sources(project_id) == 0


def test_check_saves_the_asks(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    calls = use_fake_check(monkeypatch, make_asks(requirement_id))

    response = check(client, admin_headers, project_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body.keys()) == {"source_id", "version_number", "asks"}
    assert body["version_number"] == 1
    assert len(body["asks"]) == 2
    first, second = body["asks"]
    assert first["ask_text"] == "Add a blog section to the site"
    assert first["label"] == "new"
    assert first["status"] == "open"
    assert first["source_id"] == body["source_id"]
    assert first["quote"] == QUOTE
    assert first["matched_requirement_id"] is None
    assert second["label"] == "in_scope"
    assert second["matched_requirement_id"] == requirement_id

    # The AI step got the approved items from the frozen version, and the message
    assert len(calls) == 1
    assert calls[0]["language"] == "en"
    assert calls[0]["recent_context"] == ""
    assert "blog section" in calls[0]["message_text"]
    item = calls[0]["approved_items"][0]
    assert item.id == requirement_id
    assert item.text == "Home page with the shop logo"
    assert item.dod == ["The logo shows at the top of the page"]

    assert change_sources(project_id) == 1
    assert change_rows(project_id) == 2


def test_unknown_matched_requirement_id_is_not_stored(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    asks = make_asks(requirement_id)
    asks[1] = asks[1].model_copy(update={"matched_requirement_id": 999999})
    use_fake_check(monkeypatch, asks)

    response = check(client, admin_headers, project_id)
    assert response.status_code == 200, response.text
    assert response.json()["asks"][1]["matched_requirement_id"] is None


def test_check_passes_recent_context(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    calls = use_fake_check(monkeypatch, make_asks(requirement_id))
    response = check(client, admin_headers, project_id, recent_context="Earlier chat lines")
    assert response.status_code == 200
    assert calls[0]["recent_context"] == "Earlier chat lines"


def test_message_size_limit(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    calls = use_fake_check(monkeypatch, [])

    too_long = check(client, admin_headers, project_id, message="a" * 5001)
    assert too_long.status_code == 413
    assert too_long.json()["detail"]["code"] == "too_large"
    assert calls == []
    assert change_sources(project_id) == 0

    assert check(client, admin_headers, project_id, message="a" * 5000).status_code == 200
    assert check(client, admin_headers, project_id, message="   ").status_code == 400


def test_check_stops_when_the_ai_cap_is_reached(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    calls = use_fake_check(monkeypatch, make_asks(requirement_id))
    monkeypatch.setattr("routers.changes.count_llm_calls", lambda project_id: 10**6)

    response = check(client, admin_headers, project_id)
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "llm_cap_reached"
    assert calls == []


def test_ai_failure_gives_502_and_saves_nothing(client, admin_headers, monkeypatch):
    project_id, _ = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, fail=True)

    response = check(client, admin_headers, project_id)
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "llm_failed"
    assert change_sources(project_id) == 0
    assert change_rows(project_id) == 0


def test_list_changes_newest_first(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    first = check(client, admin_headers, project_id).json()
    second = check(client, admin_headers, project_id).json()

    listing = client.get("/projects/" + str(project_id) + "/changes", headers=admin_headers)
    assert listing.status_code == 200
    ids = [change["id"] for change in listing.json()]
    assert len(ids) == 4
    assert ids == sorted(ids, reverse=True)
    assert ids[0] in [ask["id"] for ask in second["asks"]]
    assert ids[-1] in [ask["id"] for ask in first["asks"]]


# ---------- Accept and dismiss (rule R9) ----------
def test_accept_creates_an_undecided_requirement_with_evidence(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    asks = check(client, admin_headers, project_id).json()["asks"]
    change_id = asks[0]["id"]

    response = client.post(
        "/projects/" + str(project_id) + "/changes/" + str(change_id) + "/accept", headers=admin_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body.keys()) == {"change", "requirement"}
    assert body["change"]["status"] == "accepted"

    requirement = body["requirement"]
    assert requirement["text"] == "Add a blog section to the site"
    assert requirement["scope"] == "undecided"
    assert requirement["confirmation"] == "not_confirmed"
    assert requirement["origin"] == "client_said"  # the quote was found in the message
    assert requirement["human_approved"] is False
    assert len(requirement["evidence"]) == 1
    evidence = requirement["evidence"][0]
    assert evidence["match_type"] in ("exact", "approximate")
    assert evidence["quote"] == QUOTE

    # The offsets point at the quote inside the stored message
    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    source = next(item for item in detail["sources"] if item["kind"] == "change_message")
    assert evidence["source_id"] == source["id"]
    assert source["canonical_text"][evidence["start_offset"] : evidence["end_offset"]] == QUOTE
    assert any(item["id"] == requirement["id"] for item in detail["requirements"])


def test_accept_without_a_found_quote_is_user_added(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id, quote="This sentence is not in the message at all"))
    change_id = check(client, admin_headers, project_id).json()["asks"][0]["id"]

    response = client.post(
        "/projects/" + str(project_id) + "/changes/" + str(change_id) + "/accept", headers=admin_headers
    )
    assert response.status_code == 200, response.text
    requirement = response.json()["requirement"]
    assert requirement["origin"] == "user_added"
    assert requirement["scope"] == "undecided"
    assert all(item["match_type"] == "unverified" for item in requirement["evidence"])


def test_accept_without_a_quote_has_no_evidence(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id, quote=None))
    change_id = check(client, admin_headers, project_id).json()["asks"][0]["id"]

    response = client.post(
        "/projects/" + str(project_id) + "/changes/" + str(change_id) + "/accept", headers=admin_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["requirement"]["origin"] == "user_added"
    assert response.json()["requirement"]["evidence"] == []


def test_accepting_twice_fails(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    change_id = check(client, admin_headers, project_id).json()["asks"][0]["id"]
    url = "/projects/" + str(project_id) + "/changes/" + str(change_id)

    assert client.post(url + "/accept", headers=admin_headers).status_code == 200
    again = client.post(url + "/accept", headers=admin_headers)
    assert again.status_code == 400
    assert again.json()["detail"]["code"] == "bad_request"
    assert client.post(url + "/dismiss", headers=admin_headers).status_code == 400

    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    added = [r for r in detail["requirements"] if r["text"] == "Add a blog section to the site"]
    assert len(added) == 1  # not created twice


def test_in_scope_change_cannot_be_accepted(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    in_scope_id = check(client, admin_headers, project_id).json()["asks"][1]["id"]

    response = client.post(
        "/projects/" + str(project_id) + "/changes/" + str(in_scope_id) + "/accept", headers=admin_headers
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "bad_request"


def test_dismiss(client, admin_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    change_id = check(client, admin_headers, project_id).json()["asks"][0]["id"]
    url = "/projects/" + str(project_id) + "/changes/" + str(change_id)

    response = client.post(url + "/dismiss", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "dismissed"
    assert client.post(url + "/dismiss", headers=admin_headers).status_code == 400
    assert client.post(url + "/accept", headers=admin_headers).status_code == 400

    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    assert len(detail["requirements"]) == 1  # only the original one


def test_unknown_change_gives_404(client, admin_headers):
    project_id = make_project(client, admin_headers)
    base = "/projects/" + str(project_id) + "/changes/999999"
    assert client.post(base + "/accept", headers=admin_headers).status_code == 404
    assert client.post(base + "/dismiss", headers=admin_headers).status_code == 404


# ---------- Revision counter (rule R10) ----------
def test_revision_limit(client, admin_headers):
    project_id = make_project(client, admin_headers)  # revisions_included defaults to 2
    url = "/projects/" + str(project_id) + "/revisions"

    first = client.post(url, json={"note": "Round 1: colours"}, headers=admin_headers)
    assert first.status_code == 201, first.text
    assert first.json() == {"round_number": 1, "used": 1, "included": 2, "remaining": 1}

    second = client.post(url, json={"note": "Round 2: text"}, headers=admin_headers)
    assert second.status_code == 201
    assert second.json() == {"round_number": 2, "used": 2, "included": 2, "remaining": 0}

    third = client.post(url, json={"note": "Round 3"}, headers=admin_headers)
    assert third.status_code == 409
    assert third.json()["detail"]["code"] == "revision_limit_reached"
    assert "change request" in third.json()["detail"]["message"]

    listing = client.get(url, headers=admin_headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["included"] == 2
    assert body["used"] == 2
    assert [item["round_number"] for item in body["rounds"]] == [1, 2]
    assert [item["note"] for item in body["rounds"]] == ["Round 1: colours", "Round 2: text"]
    assert set(body["rounds"][0].keys()) == {"round_number", "note", "logged_at"}


def test_revision_counter_follows_revisions_included(client, admin_headers):
    project_id = make_project(client, admin_headers)
    client.patch("/projects/" + str(project_id), json={"revisions_included": 1}, headers=admin_headers)
    url = "/projects/" + str(project_id) + "/revisions"

    assert client.post(url, json={"note": "Round 1"}, headers=admin_headers).json()["remaining"] == 0
    assert client.post(url, json={"note": "Round 2"}, headers=admin_headers).status_code == 409
    assert client.post(url, json={}, headers=admin_headers).status_code in (409, 422)


def test_empty_revision_list(client, admin_headers):
    project_id = make_project(client, admin_headers)
    body = client.get("/projects/" + str(project_id) + "/revisions", headers=admin_headers).json()
    assert body == {"included": 2, "used": 0, "rounds": []}


# ---------- Access rules ----------
def test_access_rules(client, admin_headers, other_headers, monkeypatch):
    project_id, requirement_id = approved_project(client, admin_headers)
    use_fake_check(monkeypatch, make_asks(requirement_id))
    change_id = check(client, admin_headers, project_id).json()["asks"][0]["id"]
    base = "/projects/" + str(project_id)

    # Another user: 404 on every route
    assert check(client, other_headers, project_id).status_code == 404
    assert client.get(base + "/changes", headers=other_headers).status_code == 404
    assert client.post(base + "/changes/" + str(change_id) + "/accept", headers=other_headers).status_code == 404
    assert client.post(base + "/changes/" + str(change_id) + "/dismiss", headers=other_headers).status_code == 404
    assert client.post(base + "/revisions", json={"note": "x"}, headers=other_headers).status_code == 404
    assert client.get(base + "/revisions", headers=other_headers).status_code == 404

    # The owner's change request is still open
    listing = client.get(base + "/changes", headers=admin_headers).json()
    assert [c["status"] for c in listing if c["id"] == change_id] == ["open"]

    # No token: 401
    assert client.post(base + "/changes/check", json={"message_text": "Hi"}).status_code == 401
    assert client.get(base + "/changes").status_code == 401
    assert client.post(base + "/changes/" + str(change_id) + "/accept").status_code == 401
    assert client.post(base + "/revisions", json={"note": "x"}).status_code == 401
    