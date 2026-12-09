import pytest

from pipeline.types import DodCriterionOut
from services.links import reset_rate_limits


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


def add_requirement(client, headers: dict, project_id: int, text: str, scope: str = "included") -> int:
    created = client.post("/projects/" + str(project_id) + "/requirements", json={"text": text}, headers=headers)
    assert created.status_code == 201, created.text
    requirement_id = created.json()["id"]
    if scope != "undecided":
        scoped = client.patch(
            "/projects/" + str(project_id) + "/requirements/" + str(requirement_id),
            json={"scope": scope},
            headers=headers,
        )
        assert scoped.status_code == 200, scoped.text
    return requirement_id


def add_dod(client, headers: dict, project_id: int, requirement_id: int, criterion: str, how_to_test: str = "Check it"):
    return client.post(
        "/projects/" + str(project_id) + "/requirements/" + str(requirement_id) + "/dod",
        json={"criterion": criterion, "how_to_test": how_to_test},
        headers=headers,
    )


def dod_items_of(client, headers: dict, project_id: int, requirement_id: int) -> list[dict]:
    detail = client.get("/projects/" + str(project_id), headers=headers).json()
    for requirement in detail["requirements"]:
        if requirement["id"] == requirement_id:
            return requirement["dod_items"]
    raise AssertionError("requirement not found")


def use_fake_generate(monkeypatch) -> list[str]:
    """Replace the AI step. Returns the list that records which requirement texts were sent."""
    calls: list[str] = []

    def fake(requirement_text, work_type, project_id=None):
        calls.append(requirement_text)
        return [
            DodCriterionOut(
                criterion="Page loads in under 3 seconds",
                how_to_test="Open the page and time it",
                measurable=True,
                needs_input=False,
                suggested_value=None,
            ),
            DodCriterionOut(
                criterion="Looks modern",
                how_to_test="Client opinion",
                measurable=False,
                needs_input=True,
                suggested_value="3 seconds",
            ),
        ]

    monkeypatch.setattr("routers.dod.generate_dod", fake)
    return calls


# ---------- Writing your own check ----------
def test_add_a_dod_item(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")

    response = add_dod(client, admin_headers, project_id, requirement_id, "Page loads in under 3 seconds", "Time it")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["requirement_id"] == requirement_id
    assert body["criterion"] == "Page loads in under 3 seconds"
    assert body["confirmed"] is False
    assert body["measurable"] is True  # worked out by code
    assert body["needs_input"] is False
    assert body["suggested_value"] is None

    vague = add_dod(client, admin_headers, project_id, requirement_id, "Looks modern", "Client opinion")
    assert vague.status_code == 201
    assert vague.json()["measurable"] is False
    assert len(dod_items_of(client, admin_headers, project_id, requirement_id)) == 2


def test_add_dod_rejects_empty_and_unknown_requirement(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")

    assert add_dod(client, admin_headers, project_id, requirement_id, "").status_code == 422
    assert add_dod(client, admin_headers, project_id, requirement_id, "   ").status_code == 400
    assert add_dod(client, admin_headers, project_id, 999999, "Something").status_code == 404
    assert dod_items_of(client, admin_headers, project_id, requirement_id) == []


# ---------- Editing and confirming ----------
def test_patch_confirms_and_recomputes_measurable(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")
    item = add_dod(client, admin_headers, project_id, requirement_id, "Looks modern", "Client opinion").json()
    assert item["measurable"] is False
    url = "/projects/" + str(project_id) + "/dod/" + str(item["id"])

    confirmed = client.patch(url, json={"confirmed": True}, headers=admin_headers)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["confirmed"] is True
    assert confirmed.json()["measurable"] is False

    edited = client.patch(
        url,
        json={"criterion": "Page loads in under 3 seconds", "how_to_test": "Time it", "suggested_value": "3 seconds"},
        headers=admin_headers,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["criterion"] == "Page loads in under 3 seconds"
    assert edited.json()["measurable"] is True  # recomputed by code
    assert edited.json()["suggested_value"] == "3 seconds"
    assert edited.json()["confirmed"] is True  # untouched by this edit

    cleared = client.patch(url, json={"suggested_value": None}, headers=admin_headers)
    assert cleared.json()["suggested_value"] is None


def test_patch_rejects_bad_fields(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")
    item = add_dod(client, admin_headers, project_id, requirement_id, "Page opens").json()
    url = "/projects/" + str(project_id) + "/dod/" + str(item["id"])

    assert client.patch(url, json={"measurable": True}, headers=admin_headers).status_code == 422
    assert client.patch(url, json={"criterion": ""}, headers=admin_headers).status_code == 422
    assert client.patch(url, json={"criterion": "   "}, headers=admin_headers).status_code == 400
    assert client.patch(url, json={"confirmed": None}, headers=admin_headers).status_code == 400
    assert client.patch(url, json={"criterion": None}, headers=admin_headers).status_code == 400
    assert client.patch("/projects/" + str(project_id) + "/dod/999999", json={"confirmed": True}, headers=admin_headers).status_code == 404


# ---------- Deleting ----------
def test_delete_a_dod_item(client, admin_headers):
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")
    item = add_dod(client, admin_headers, project_id, requirement_id, "Page opens").json()
    url = "/projects/" + str(project_id) + "/dod/" + str(item["id"])

    assert client.delete(url, headers=admin_headers).status_code == 204
    assert dod_items_of(client, admin_headers, project_id, requirement_id) == []
    assert client.delete(url, headers=admin_headers).status_code == 404


# ---------- Suggesting checks (the AI step is replaced) ----------
def test_generate_only_for_included_requirements_without_checks(client, admin_headers, monkeypatch):
    calls = use_fake_generate(monkeypatch)
    project_id = make_project(client, admin_headers)
    needs_checks = add_requirement(client, admin_headers, project_id, "Contact form")
    has_checks = add_requirement(client, admin_headers, project_id, "Home page")
    excluded = add_requirement(client, admin_headers, project_id, "Blog", scope="excluded")
    undecided = add_requirement(client, admin_headers, project_id, "Shop", scope="undecided")
    add_dod(client, admin_headers, project_id, has_checks, "Page opens")

    response = client.post("/projects/" + str(project_id) + "/dod/generate", headers=admin_headers)
    assert response.status_code == 200, response.text
    items = response.json()
    assert len(items) == 2
    assert {item["requirement_id"] for item in items} == {needs_checks}
    assert all(item["confirmed"] is False for item in items)
    assert calls == ["Contact form"]  # the AI step ran once, for the right requirement

    assert len(dod_items_of(client, admin_headers, project_id, needs_checks)) == 2
    assert len(dod_items_of(client, admin_headers, project_id, has_checks)) == 1  # untouched
    assert dod_items_of(client, admin_headers, project_id, excluded) == []
    assert dod_items_of(client, admin_headers, project_id, undecided) == []

    # A second call finds nothing left to do and does not call the AI step again
    again = client.post("/projects/" + str(project_id) + "/dod/generate", headers=admin_headers)
    assert again.status_code == 200
    assert again.json() == []
    assert len(calls) == 1


def test_generate_with_nothing_included_returns_empty(client, admin_headers, monkeypatch):
    calls = use_fake_generate(monkeypatch)
    project_id = make_project(client, admin_headers)
    response = client.post("/projects/" + str(project_id) + "/dod/generate", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == []
    assert calls == []


def test_generate_stops_when_the_ai_cap_is_reached(client, admin_headers, monkeypatch):
    calls = use_fake_generate(monkeypatch)
    monkeypatch.setattr("routers.dod.count_llm_calls", lambda project_id: 10**6)
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Contact form")

    response = client.post("/projects/" + str(project_id) + "/dod/generate", headers=admin_headers)
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "llm_cap_reached"
    assert calls == []
    assert dod_items_of(client, admin_headers, project_id, requirement_id) == []


# ---------- Works together with the finalise gate ----------
def test_generated_and_confirmed_checks_let_the_gate_pass(client, admin_headers, monkeypatch):
    use_fake_generate(monkeypatch)
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Contact form")
    client.patch(
        "/projects/" + str(project_id),
        json={
            "deadline_date": "2026-12-31",
            "deadline_reason": "Shop launch",
            "deadline_fixed": True,
            "approver_name": "Rahul Sharma",
        },
        headers=admin_headers,
    )
    finalise_url = "/projects/" + str(project_id) + "/finalise"

    blocked = client.post(finalise_url, headers=admin_headers)
    assert blocked.status_code == 422
    assert [f["code"] for f in blocked.json()["detail"]["failures"]] == ["included_without_dod"]

    generate_url = "/projects/" + str(project_id) + "/dod/generate"
    generated = client.post(generate_url, headers=admin_headers).json()
    blocked = client.post(finalise_url, headers=admin_headers)
    assert {f["code"] for f in blocked.json()["detail"]["failures"]} == {"dod_unconfirmed"}

    for item in generated:
        item_url = "/projects/" + str(project_id) + "/dod/" + str(item["id"])
        confirmed = client.patch(item_url, json={"confirmed": True}, headers=admin_headers)
        assert confirmed.status_code == 200

    done = client.post(finalise_url, headers=admin_headers)
    assert done.status_code == 201, done.text
    codes = [warning["code"] for warning in done.json()["warnings"]]
    assert "dod_not_measurable" in codes  # one confirmed check was not measurable: a warning, not a block
    assert dod_items_of(client, admin_headers, project_id, requirement_id)


# ---------- Access rules ----------
def test_dod_access_rules(client, admin_headers, other_headers, monkeypatch):
    use_fake_generate(monkeypatch)
    project_id = make_project(client, admin_headers)
    requirement_id = add_requirement(client, admin_headers, project_id, "Home page")
    item = add_dod(client, admin_headers, project_id, requirement_id, "Page opens").json()
    base = "/projects/" + str(project_id)
    item_url = base + "/dod/" + str(item["id"])

    # Another user: 404 everywhere
    assert client.post(base + "/dod/generate", headers=other_headers).status_code == 404
    assert add_dod(client, other_headers, project_id, requirement_id, "Hack").status_code == 404
    assert client.patch(item_url, json={"confirmed": True}, headers=other_headers).status_code == 404
    assert client.delete(item_url, headers=other_headers).status_code == 404

    # No token: 401
    assert client.post(base + "/dod/generate").status_code == 401
    assert client.patch(item_url, json={"confirmed": True}).status_code == 401
    assert client.delete(item_url).status_code == 401

    # A check of project one cannot be reached through project two
    other_project = make_project(client, admin_headers)
    wrong_url = "/projects/" + str(other_project) + "/dod/" + str(item["id"])
    assert client.patch(wrong_url, json={"confirmed": True}, headers=admin_headers).status_code == 404
    assert add_dod(client, admin_headers, other_project, requirement_id, "Wrong project").status_code == 404
    assert dod_items_of(client, admin_headers, project_id, requirement_id)[0]["confirmed"] is False