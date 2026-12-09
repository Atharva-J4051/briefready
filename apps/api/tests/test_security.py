import re
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import func, select

from config import settings
from db import SessionLocal
from models import (
    ChangeRequest,
    ClientLink,
    ConfirmationRow,
    DodItem,
    Evidence,
    Flag,
    LlmCall,
    Question,
    Requirement,
    Revision,
    Source,
    User,
    Version,
)
from services.links import hash_token, reset_rate_limits
from services.llm_log import log_llm_call

ADMIN_EMAIL = "admin@test.local"
PUBLIC_PATHS = {"/health", "/auth/login"}  # open on purpose, plus everything under /c/
QUESTION_KEYS = {"id", "text", "options", "why_it_matters", "glossary_terms", "status", "answer_kind", "answer_text"}
METHODS = ("get", "post", "patch", "put", "delete")


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    reset_rate_limits()
    yield


# ---------- Building the route list from the app itself ----------
def openapi() -> dict:
    from main import app

    return app.openapi()


def freelancer_routes() -> list[tuple[str, str, dict]]:
    """Every (method, path, operation) that is not a public or client route."""
    routes = []
    for path, methods in openapi()["paths"].items():
        if path.startswith("/c/") or path in PUBLIC_PATHS:
            continue
        for method, operation in methods.items():
            if method in METHODS:
                routes.append((method, path, operation))
    return routes


def resolve(schema: dict, components: dict) -> dict:
    if "$ref" in schema:
        return resolve(components[schema["$ref"].split("/")[-1]], components)
    return schema


def sample_value(schema: dict, components: dict):
    """A small valid value for a JSON schema, so body checks pass and the owner check is what answers."""
    schema = resolve(schema, components)
    if "anyOf" in schema:
        options = [option for option in schema["anyOf"] if option.get("type") != "null"]
        return sample_value(options[0], components) if options else None
    if "enum" in schema:
        return schema["enum"][0]
    if "const" in schema:
        return schema["const"]
    kind = schema.get("type")
    if kind == "string":
        return "x" * max(1, schema.get("minLength", 1))
    if kind == "integer":
        return max(1, schema.get("minimum", 1))
    if kind == "number":
        return 1
    if kind == "boolean":
        return True
    if kind == "array":
        return []
    if kind == "object":
        required = schema.get("required", [])
        return {name: sample_value(schema["properties"][name], components) for name in required}
    return "x"


def fill_path(path: str, project_id: int) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(project_id) if m.group(1) == "project_id" else "999999", path)


def send(client, method: str, path: str, operation: dict, project_id: int, headers: dict | None = None):
    components = openapi()["components"]["schemas"]
    kwargs: dict = {"headers": headers or {}}
    content = (operation.get("requestBody") or {}).get("content", {})
    if "application/json" in content:
        kwargs["json"] = sample_value(content["application/json"]["schema"], components)
    elif "multipart/form-data" in content:
        schema = resolve(content["multipart/form-data"]["schema"], components)
        data, files = {}, {}
        for name in schema.get("required", []):
            prop = resolve(schema["properties"][name], components)
            if prop.get("format") == "binary":
                files[name] = ("chat.txt", b"hello")
            else:
                data[name] = str(sample_value(prop, components))
        if data:
            kwargs["data"] = data
        if files:
            kwargs["files"] = files
    return client.request(method.upper(), fill_path(path, project_id), **kwargs)


def label(method: str, path: str) -> str:
    return method.upper() + " " + path


# ---------- Other helpers ----------
def make_project(client, headers: dict) -> int:
    response = client.post(
        "/projects", json={"name": "Client site", "work_type": "website", "language": "en"}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def user_id_of(email: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == email))


def make_token(user_id: int, secret: str | None = None, hours: float = 24) -> str:
    payload = {"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(hours=hours)}
    return jwt.encode(payload, settings.JWT_SECRET if secret is None else secret, algorithm="HS256")


def add_questions(project_id: int, count: int = 3) -> None:
    with SessionLocal() as db:
        for index in range(count):
            db.add(
                Question(
                    project_id=project_id,
                    topic_id="topic_" + str(index),
                    topic_label="Label " + str(index),
                    text={"en": "Question " + str(index) + "?", "hinglish": "Sawal " + str(index) + "?"},
                    options=[{"en": "Option A", "hinglish": "Vikalp A"}, {"en": "Option B", "hinglish": "Vikalp B"}],
                    why_it_matters={"en": "It matters.", "hinglish": "Yeh zaroori hai."},
                    glossary_terms=[],
                    rank=index + 1,
                    status="draft",
                )
            )
        db.commit()


def table_count(model, **filters) -> int:
    with SessionLocal() as db:
        statement = select(func.count()).select_from(model)
        for name, value in filters.items():
            statement = statement.where(getattr(model, name) == value)
        return db.scalar(statement)


def rich_project(client, headers: dict) -> dict:
    """A project with rows in every table that points at a project. Returns ids and both link tokens."""
    project_id = make_project(client, headers)
    base = "/projects/" + str(project_id)
    patched = client.patch(
        base,
        json={
            "deadline_date": "2026-12-31",
            "deadline_reason": "Shop launch",
            "deadline_fixed": True,
            "approver_name": "Rahul Sharma",
        },
        headers=headers,
    )
    assert patched.status_code == 200, patched.text

    created = client.post(base + "/requirements", json={"text": "Home page with the shop logo"}, headers=headers)
    requirement_id = created.json()["id"]
    scoped = client.patch(base + "/requirements/" + str(requirement_id), json={"scope": "included"}, headers=headers)
    assert scoped.status_code == 200, scoped.text

    with SessionLocal() as db:
        dod = DodItem(
            requirement_id=requirement_id,
            criterion="The logo shows at the top of the page",
            how_to_test="Open the page and look",
            measurable=True,
            needs_input=False,
            confirmed=True,
        )
        source = Source(
            project_id=project_id,
            kind="text",
            raw_text="Please build a home page.",
            redacted_text="Please build a home page.",
            canonical_text="Please build a home page.",
            redaction_map=[],
        )
        db.add_all([dod, source])
        db.flush()
        db.add(
            Evidence(
                requirement_id=requirement_id,
                source_id=source.id,
                start_offset=0,
                end_offset=len(source.canonical_text),
                quote=source.canonical_text,
                match_type="exact",
            )
        )
        flag = Flag(project_id=project_id, kind="missing", topic_id="logo", reason="Logo size", severity="low", status="open")
        change = ChangeRequest(
            project_id=project_id,
            source_id=source.id,
            ask_text="Add a blog",
            label="new",
            reason="Not in the brief",
            quote=None,
            reply_draft="Happy to add it as a paid change.",
            status="open",
        )
        db.add_all([flag, change])
        db.commit()
        dod_id, flag_id, change_id, source_id = dod.id, flag.id, change.id, source.id

    add_questions(project_id)
    published = client.post(base + "/questions/publish", headers=headers)
    assert published.status_code == 201, published.text
    questions_token = published.json()["link"]["token"]
    questions_link_id = published.json()["link"]["id"]

    finalised = client.post(base + "/finalise", headers=headers)
    assert finalised.status_code == 201, finalised.text
    confirm_token = finalised.json()["confirm_link"]["token"]
    confirmed = client.post("/c/" + confirm_token + "/confirm", json={"name": "Rahul Sharma", "is_approver": True})
    assert confirmed.status_code == 200, confirmed.text

    revision = client.post(base + "/revisions", json={"note": "Round 1"}, headers=headers)
    assert revision.status_code == 201, revision.text
    log_llm_call("analyse", "v1", "test-model", 10, 10, 5, 0.0, project_id)

    return {
        "project_id": project_id,
        "requirement_id": requirement_id,
        "dod_id": dod_id,
        "flag_id": flag_id,
        "change_id": change_id,
        "source_id": source_id,
        "questions_token": questions_token,
        "questions_link_id": questions_link_id,
        "confirm_token": confirm_token,
    }


# ---------- 1. Logins: every freelancer route ----------
def test_the_route_list_is_found(client):
    routes = {label(method, path) for method, path, _ in freelancer_routes()}
    assert len(routes) >= 25, sorted(routes)
    expected = {
        "POST /projects",
        "GET /projects",
        "DELETE /projects/{project_id}",
        "POST /projects/{project_id}/finalise",
        "GET /projects/{project_id}/versions",
        "POST /projects/{project_id}/analyse",
        "POST /projects/{project_id}/questions/publish",
        "POST /projects/{project_id}/dod/generate",
        "POST /projects/{project_id}/changes/check",
        "POST /projects/{project_id}/revisions",
    }
    assert expected <= routes, sorted(expected - routes)


def test_no_token_gives_401_on_every_freelancer_route(client):
    for method, path, operation in freelancer_routes():
        response = send(client, method, path, operation, 1)
        assert response.status_code == 401, label(method, path) + " answered " + str(response.status_code)


def test_another_users_token_gives_404_on_every_project_route(client, admin_headers, other_headers):
    project_id = make_project(client, admin_headers)
    checked = 0
    for method, path, operation in freelancer_routes():
        if "{project_id}" not in path:
            continue
        response = send(client, method, path, operation, project_id, other_headers)
        assert response.status_code == 404, (
            label(method, path) + " answered " + str(response.status_code) + ": " + response.text[:200]
        )
        checked += 1
    assert checked >= 20
    # The owner's project is still there
    assert client.get("/projects/" + str(project_id), headers=admin_headers).status_code == 200


def test_malformed_authorization_headers_give_401(client):
    admin_id = user_id_of(ADMIN_EMAIL)
    unsigned = jwt.encode({"sub": str(admin_id), "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, None, algorithm="none")
    bad_headers = [
        "Bearer",
        "Bearer not-a-jwt",
        "Bearer a.b.c",
        "Basic dXNlcjpwYXNz",
        "garbage",
        "Bearer " + unsigned,  # a token with no signature
        "Bearer " + make_token(admin_id, secret="not-the-real-secret-but-long-enough-123456"),
        "Bearer " + make_token(999999),  # a valid signature, but the user does not exist
        "Bearer " + jwt.encode({"sub": "abc", "exp": datetime.now(timezone.utc) + timedelta(hours=1)}, settings.JWT_SECRET, algorithm="HS256"),
        "Bearer " + jwt.encode({"exp": datetime.now(timezone.utc) + timedelta(hours=1)}, settings.JWT_SECRET, algorithm="HS256"),
    ]
    for header in bad_headers:
        response = client.get("/projects", headers={"Authorization": header})
        assert response.status_code == 401, header[:40] + " answered " + str(response.status_code)
        assert response.json()["detail"]["code"] == "unauthorized"


def test_expired_and_bad_tokens_are_rejected_on_every_freelancer_route(client):
    admin_id = user_id_of(ADMIN_EMAIL)
    good = make_token(admin_id)
    assert client.get("/projects", headers={"Authorization": "Bearer " + good}).status_code == 200  # control

    for name, token in (("expired", make_token(admin_id, hours=-1)), ("garbage", "garbage")):
        for method, path, operation in freelancer_routes():
            response = send(client, method, path, operation, 1, {"Authorization": "Bearer " + token})
            assert response.status_code == 401, name + " token on " + label(method, path) + " answered " + str(
                response.status_code
            )


def test_client_routes_need_no_login(client, admin_headers):
    # An unknown link is 404, never 401: these routes do not ask for a login
    assert client.get("/c/no-such-token").status_code == 404
    assert client.get("/c/no-such-token", headers={"Authorization": "Bearer garbage"}).status_code == 404
    assert client.get("/c/no-such-token/questions").status_code == 404
    assert client.get("/c/no-such-token/confirmation").status_code == 404

    data = rich_project(client, admin_headers)
    assert client.get("/c/" + data["questions_token"]).status_code == 200
    assert client.get("/c/" + data["questions_token"] + "/questions").status_code == 200
    assert client.get("/c/" + data["confirm_token"] + "/confirmation").status_code == 200

    # Open routes found in the app, for the record
    open_client_routes = [p for p in openapi()["paths"] if p.startswith("/c/")]
    assert open_client_routes, "no client routes found"


def test_every_client_route_rejects_unknown_tokens(client):
    for path, methods in openapi()["paths"].items():
        if not path.startswith("/c/"):
            continue
        for method in methods:
            if method not in METHODS:
                continue
            url = path.replace("{token}", "no-such-token")
            kwargs = {"json": {"question_id": 1, "answer_kind": "not_sure", "name": "x", "is_approver": True}} if method != "get" else {}
            response = client.request(method.upper(), url, **kwargs)
            assert response.status_code == 404, label(method, path) + " answered " + str(response.status_code)


# ---------- Objects of another project cannot be reached through your own project ----------
def test_objects_cannot_be_reached_through_another_project(client, admin_headers, other_headers):
    data = rich_project(client, admin_headers)
    mine = make_project(client, other_headers)
    base = "/projects/" + str(mine)

    attempts = [
        ("patch", base + "/requirements/" + str(data["requirement_id"]), {"text": "Hijacked"}),
        ("patch", base + "/dod/" + str(data["dod_id"]), {"confirmed": False}),
        ("delete", base + "/dod/" + str(data["dod_id"]), None),
        ("post", base + "/requirements/" + str(data["requirement_id"]) + "/dod", {"criterion": "x", "how_to_test": "y"}),
        ("patch", base + "/flags/" + str(data["flag_id"]), {"status": "resolved"}),
        ("post", base + "/changes/" + str(data["change_id"]) + "/accept", None),
        ("post", base + "/changes/" + str(data["change_id"]) + "/dismiss", None),
        ("post", base + "/links/" + str(data["questions_link_id"]) + "/revoke", None),
        ("get", base + "/versions/1", None),
    ]
    for method, url, body in attempts:
        kwargs = {"json": body} if body is not None else {}
        response = client.request(method.upper(), url, headers=other_headers, **kwargs)
        assert response.status_code == 404, method.upper() + " " + url + " answered " + str(response.status_code)

    # Nothing of the owner's changed
    detail = client.get("/projects/" + str(data["project_id"]), headers=admin_headers).json()
    requirement = next(r for r in detail["requirements"] if r["id"] == data["requirement_id"])
    assert requirement["text"] == "Home page with the shop logo"
    assert requirement["dod_items"][0]["confirmed"] is True
    assert client.get("/c/" + data["questions_token"]).status_code == 200  # the link was not revoked


# ---------- 2. Client tokens are never stored ----------
def test_raw_client_tokens_never_appear_in_the_database(client, admin_headers):
    data = rich_project(client, admin_headers)
    tokens = [data["questions_token"], data["confirm_token"]]

    with SessionLocal() as db:
        # Every column of client_links
        for link in db.scalars(select(ClientLink)):
            for column in ClientLink.__table__.columns:
                value = str(getattr(link, column.name))
                for token in tokens:
                    assert token not in value, "client_links." + column.name
        stored_hashes = {link.token_hash for link in db.scalars(select(ClientLink))}
        for token in tokens:
            assert hash_token(token) in stored_hashes

        # Every column of every table
        for table in ClientLink.metadata.sorted_tables:
            for row in db.execute(table.select()):
                text = " ".join(str(value) for value in row)
                for token in tokens:
                    assert token not in text, "table " + table.name


def test_tokens_are_long_and_different(client, admin_headers):
    data = rich_project(client, admin_headers)
    assert len(data["questions_token"]) >= 32
    assert len(data["confirm_token"]) >= 32
    assert data["questions_token"] != data["confirm_token"]


# ---------- 3. Deleting a project removes everything about it ----------
def test_delete_project_removes_rows_from_every_table(client, admin_headers):
    data = rich_project(client, admin_headers)
    project_id = data["project_id"]

    # A second project of the same user must not be touched
    other_project = make_project(client, admin_headers)
    with SessionLocal() as db:
        db.add(
            Source(
                project_id=other_project,
                kind="text",
                raw_text="Keep me",
                redacted_text="Keep me",
                canonical_text="Keep me",
                redaction_map=[],
            )
        )
        db.commit()

    models = [Source, Requirement, Evidence, Flag, Question, DodItem, Version, ClientLink, ConfirmationRow, ChangeRequest, Revision]
    before = {model.__tablename__: table_count(model) for model in models}
    for name, count in before.items():
        assert count > 0, "the test project has no rows in " + name
    assert table_count(LlmCall, project_id=project_id) > 0
    assert before["sources"] == 2

    response = client.delete("/projects/" + str(project_id), headers=admin_headers)
    assert response.status_code in (200, 204), response.text

    after = {model.__tablename__: table_count(model) for model in models}
    assert after["sources"] == 1  # only the other project's source is left
    for name, count in after.items():
        if name != "sources":
            assert count == 0, name + " still has " + str(count) + " row(s) after the delete"
    assert table_count(LlmCall, project_id=project_id) == 0

    # The links stop working, the project is gone, the other project is fine
    assert client.get("/c/" + data["questions_token"]).status_code == 404
    assert client.get("/c/" + data["confirm_token"] + "/confirmation").status_code == 404
    assert client.get("/projects/" + str(project_id), headers=admin_headers).status_code == 404
    assert client.get("/projects/" + str(other_project), headers=admin_headers).status_code == 200


def test_delete_project_access_rules(client, admin_headers, other_headers):
    project_id = make_project(client, admin_headers)
    url = "/projects/" + str(project_id)
    assert client.delete(url).status_code == 401
    assert client.delete(url, headers=other_headers).status_code == 404
    assert client.get(url, headers=admin_headers).status_code == 200
    assert client.delete("/projects/999999", headers=admin_headers).status_code == 404


# ---------- 4. What the client can see ----------
def test_questions_route_exposes_only_allowed_keys(client, admin_headers):
    data = rich_project(client, admin_headers)
    add_questions(data["project_id"], 1)  # a new DRAFT question the client must not see

    response = client.get("/c/" + data["questions_token"] + "/questions")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"language", "total", "answered", "questions"}
    assert body["total"] == 3
    assert len(body["questions"]) == 3
    for question in body["questions"]:
        assert set(question.keys()) == QUESTION_KEYS
    for hidden in ("topic_id", "project_id", "rank", "topic_label", "name", "approver", "Rahul", "Home page"):
        assert hidden not in response.text, hidden


def test_confirm_view_does_not_leak_other_projects(client, admin_headers, other_headers):
    mine = rich_project(client, admin_headers)
    other = make_project(client, other_headers)
    with SessionLocal() as db:
        db.add(
            Requirement(
                project_id=other,
                text="SECRET requirement of another user",
                origin="user_added",
                scope="included",
                confirmation="not_confirmed",
                human_approved=False,
            )
        )
        db.commit()

    for path in ("/confirmation",):
        response = client.get("/c/" + mine["confirm_token"] + path)
        assert response.status_code == 200
        assert "SECRET" not in response.text
    for path in ("", "/questions"):
        response = client.get("/c/" + mine["questions_token"] + path)
        assert "SECRET" not in response.text


def test_rate_limit_counts_each_link_separately(client, admin_headers):
    first = rich_project(client, admin_headers)
    second_project = rich_project(client, admin_headers)
    for _ in range(60):
        assert client.get("/c/" + first["questions_token"]).status_code == 200
    limited = client.get("/c/" + first["questions_token"])
    assert limited.status_code == 429
    assert limited.json()["detail"]["code"] == "rate_limited"
    second_count = 1 if client.get("/c/" + second_project["questions_token"]).status_code == 200 else 0
    assert second_count == 1
    