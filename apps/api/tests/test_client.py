import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from db import SessionLocal
from models import ClientLink, Evidence, Flag, Question, Requirement, Source
from services.links import create_link, reset_rate_limits

QUESTION_KEYS = {"id", "text", "options", "why_it_matters", "glossary_terms", "status", "answer_kind", "answer_text"}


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


def add_questions(project_id: int, count: int = 3, ranks: list[int] | None = None) -> list[int]:
    """Insert draft questions straight into the database. Returns their ids."""
    ids = []
    with SessionLocal() as db:
        for index in range(count):
            question = Question(
                project_id=project_id,
                topic_id="topic_" + str(index),
                topic_label="Label " + str(index),
                text={"en": "Question " + str(index) + "?", "hinglish": "Sawal " + str(index) + "?"},
                options=[{"en": "Option A", "hinglish": "Vikalp A"}, {"en": "Option B", "hinglish": "Vikalp B"}],
                why_it_matters={"en": "It matters.", "hinglish": "Yeh zaroori hai."},
                glossary_terms=[],
                rank=ranks[index] if ranks else index + 1,
                status="draft",
            )
            db.add(question)
            db.flush()
            ids.append(question.id)
        db.commit()
    return ids


def add_flag(project_id: int, topic_id: str, status: str = "open") -> int:
    with SessionLocal() as db:
        flag = Flag(project_id=project_id, kind="missing", topic_id=topic_id, reason="Missing", severity="high", status=status)
        db.add(flag)
        db.commit()
        return flag.id


def publish(client, headers: dict, project_id: int):
    response = client.post("/projects/" + str(project_id) + "/questions/publish", headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def ready_project(client, headers: dict, count: int = 3):
    """A project with published questions. Returns (project_id, question_ids, token, link_id)."""
    project_id = make_project(client, headers)
    question_ids = add_questions(project_id, count)
    body = publish(client, headers, project_id)
    return project_id, question_ids, body["link"]["token"], body["link"]["id"]


def answer(client, token: str, question_id: int, **fields):
    body = {"question_id": question_id}
    body.update(fields)
    return client.post("/c/" + token + "/answers", json=body)


def row_count(model, **filters) -> int:
    with SessionLocal() as db:
        statement = select(func.count()).select_from(model)
        for name, value in filters.items():
            statement = statement.where(getattr(model, name) == value)
        return db.scalar(statement)


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# ---------- Publishing ----------
def test_publish_caps_at_7_and_returns_a_token(client, admin_headers):
    project_id = make_project(client, admin_headers)
    # 9 questions with ranks 9, 8, ... 1 (inserted in reverse importance)
    add_questions(project_id, 9, ranks=[9, 8, 7, 6, 5, 4, 3, 2, 1])

    body = publish(client, admin_headers, project_id)
    link = body["link"]
    assert set(link.keys()) == {"id", "kind", "token", "url_path", "expires_at"}
    assert link["kind"] == "questions"
    assert len(link["token"]) >= 32
    assert link["url_path"] == "/c/" + link["token"]
    days = (parse_time(link["expires_at"]) - datetime.now(timezone.utc)).total_seconds() / 86400
    assert 6.9 < days < 7.1

    assert len(body["questions"]) == 7
    assert [q["rank"] for q in body["questions"]] == [1, 2, 3, 4, 5, 6, 7]  # the most important ones, in order
    assert all(q["status"] == "published" for q in body["questions"])
    assert row_count(Question, project_id=project_id, status="published") == 7
    assert row_count(Question, project_id=project_id, status="draft") == 2


def test_publish_without_questions_gives_400(client, admin_headers):
    project_id = make_project(client, admin_headers)
    response = client.post("/projects/" + str(project_id) + "/questions/publish", headers=admin_headers)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "bad_request"


def test_database_holds_only_the_hash(client, admin_headers):
    project_id, _, token, link_id = ready_project(client, admin_headers)
    with SessionLocal() as db:
        link = db.get(ClientLink, link_id)
        assert link.token_hash == hashlib.sha256(token.encode("utf-8")).hexdigest()
        for column in ClientLink.__table__.columns:
            assert token not in str(getattr(link, column.name)), column.name


def test_publishing_again_makes_a_new_link_and_keeps_the_old_one(client, admin_headers):
    project_id, _, first_token, _ = ready_project(client, admin_headers)
    second = publish(client, admin_headers, project_id)
    assert second["link"]["token"] != first_token
    assert client.get("/c/" + first_token).status_code == 200
    assert client.get("/c/" + second["link"]["token"]).status_code == 200
    assert len(second["questions"]) == 3


def test_publish_access_rules(client, admin_headers, other_headers):
    project_id = make_project(client, admin_headers)
    add_questions(project_id)
    url = "/projects/" + str(project_id) + "/questions/publish"
    assert client.post(url, headers=other_headers).status_code == 404
    assert client.post(url).status_code == 401


# ---------- Revoking ----------
def test_revoked_link_gives_410(client, admin_headers):
    project_id, _, token, link_id = ready_project(client, admin_headers)
    assert client.get("/c/" + token).status_code == 200

    revoke = client.post("/projects/" + str(project_id) + "/links/" + str(link_id) + "/revoke", headers=admin_headers)
    assert revoke.status_code == 204

    response = client.get("/c/" + token)
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "link_revoked"
    assert client.get("/c/" + token + "/questions").status_code == 410


def test_revoke_access_rules(client, admin_headers, other_headers):
    project_one, _, token, link_id = ready_project(client, admin_headers)
    project_two = make_project(client, admin_headers)
    url = "/projects/" + str(project_one) + "/links/" + str(link_id) + "/revoke"

    assert client.post(url, headers=other_headers).status_code == 404
    assert client.post(url).status_code == 401
    wrong_project = client.post(
        "/projects/" + str(project_two) + "/links/" + str(link_id) + "/revoke", headers=admin_headers
    )
    assert wrong_project.status_code == 404
    assert client.get("/c/" + token).status_code == 200  # still working


# ---------- Unknown and expired links ----------
def test_unknown_token_gives_404(client):
    response = client.get("/c/this-token-does-not-exist")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "not_found"
    assert client.get("/c/this-token-does-not-exist/questions").status_code == 404
    assert client.post("/c/this-token-does-not-exist/answers", json={"question_id": 1, "answer_kind": "not_sure"}).status_code == 404


def test_expired_link_gives_410(client, admin_headers):
    _, _, token, link_id = ready_project(client, admin_headers)
    with SessionLocal() as db:
        db.execute(update(ClientLink).where(ClientLink.id == link_id).values(expires_at=datetime.now(timezone.utc) - timedelta(days=1)))
        db.commit()
    response = client.get("/c/" + token)
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "link_expired"


# ---------- What the client sees ----------
def test_link_info_keys(client, admin_headers):
    _, _, token, _ = ready_project(client, admin_headers)
    response = client.get("/c/" + token)
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"kind", "expires_at", "language"}
    assert body["kind"] == "questions"
    assert body["language"] == "en"


def test_questions_route_exposes_only_allowed_keys(client, admin_headers):
    project_id, _, token, _ = ready_project(client, admin_headers, count=3)
    add_questions(project_id, 1)  # a new DRAFT question the client must not see

    response = client.get("/c/" + token + "/questions")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"language", "total", "answered", "questions"}
    assert body["total"] == 3
    assert body["answered"] == 0
    assert len(body["questions"]) == 3
    for question in body["questions"]:
        assert set(question.keys()) == QUESTION_KEYS
    for hidden in ("topic_id", "project_id", "rank", "topic_label", "name"):
        assert hidden not in response.text


def test_confirm_link_cannot_use_the_question_routes(client, admin_headers):
    project_id, question_ids, _, _ = ready_project(client, admin_headers)
    with SessionLocal() as db:
        _, confirm_token = create_link(db, project_id, "confirm", None, 14)
        db.commit()

    assert client.get("/c/" + confirm_token).json()["kind"] == "confirm"
    assert client.get("/c/" + confirm_token + "/questions").status_code == 400
    response = answer(client, confirm_token, question_ids[0], answer_kind="not_sure")
    assert response.status_code == 400


# ---------- Answers (rule R4) ----------
def test_option_answer_creates_source_evidence_and_requirement(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    response = answer(client, token, question_ids[0], answer_kind="option", option_index=1)
    assert response.status_code == 200, response.text
    assert response.json() == {"answered": 1, "total": 3, "question_status": "answered"}

    with SessionLocal() as db:
        source = db.scalar(select(Source).where(Source.project_id == project_id, Source.kind == "client_answer"))
        assert source.canonical_text == "Option B"
        requirement = db.scalar(select(Requirement).where(Requirement.project_id == project_id))
        assert requirement.text == "Label 0: Option B"
        assert requirement.origin == "client_said"
        assert requirement.scope == "undecided"
        assert requirement.confirmation == "confirmed"
        evidence = db.scalar(select(Evidence).where(Evidence.requirement_id == requirement.id))
        assert evidence.source_id == source.id
        assert evidence.start_offset == 0
        assert evidence.end_offset == len(source.canonical_text)
        assert evidence.quote == source.canonical_text
        assert evidence.match_type == "exact"
        question = db.get(Question, question_ids[0])
        assert question.status == "answered"
        assert question.answer_kind == "option"
        assert question.answer_text == "Option B"
        assert question.answered_at is not None

    # The freelancer sees the new requirement with its evidence
    detail = client.get("/projects/" + str(project_id), headers=admin_headers).json()
    assert len(detail["requirements"]) == 1
    assert detail["requirements"][0]["evidence"][0]["match_type"] == "exact"

    # The client sees the progress
    progress = client.get("/c/" + token + "/questions").json()
    assert progress["answered"] == 1
    assert progress["questions"][0]["status"] == "answered"


def test_hinglish_option_text_is_stored_but_requirement_uses_english(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    response = answer(client, token, question_ids[0], answer_kind="option", option_index=0, lang="hinglish")
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        source = db.scalar(select(Source).where(Source.project_id == project_id, Source.kind == "client_answer"))
        assert source.canonical_text == "Vikalp A"
        requirement = db.scalar(select(Requirement).where(Requirement.project_id == project_id))
        assert requirement.text == "Label 0: Option A"


def test_custom_answer(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    response = answer(client, token, question_ids[1], answer_kind="custom", answer_text="About 5 pages")
    assert response.status_code == 200, response.text
    assert response.json()["question_status"] == "answered"
    with SessionLocal() as db:
        requirement = db.scalar(select(Requirement).where(Requirement.project_id == project_id))
        assert requirement.text == "Label 1: About 5 pages"
        question = db.get(Question, question_ids[1])
        assert question.answer_kind == "custom"
        assert question.answer_text == "About 5 pages"


def test_not_sure_changes_nothing_else(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    flag_id = add_flag(project_id, "topic_0")

    response = answer(client, token, question_ids[0], answer_kind="not_sure")
    assert response.status_code == 200, response.text
    assert response.json() == {"answered": 0, "total": 3, "question_status": "not_sure"}

    assert row_count(Requirement, project_id=project_id) == 0
    assert row_count(Source, project_id=project_id, kind="client_answer") == 0
    with SessionLocal() as db:
        assert db.get(Flag, flag_id).status == "open"
        assert db.get(Question, question_ids[0]).status == "not_sure"

    # A "not sure" question can still be answered later
    later = answer(client, token, question_ids[0], answer_kind="option", option_index=0)
    assert later.status_code == 200
    assert later.json()["question_status"] == "answered"


def test_answer_resolves_flags_of_the_same_topic_only(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    same_topic = add_flag(project_id, "topic_0")
    other_topic = add_flag(project_id, "something_else")

    response = answer(client, token, question_ids[0], answer_kind="option", option_index=0)
    assert response.status_code == 200
    with SessionLocal() as db:
        assert db.get(Flag, same_topic).status == "resolved"
        assert db.get(Flag, other_topic).status == "open"


def test_answering_twice_is_rejected(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    assert answer(client, token, question_ids[0], answer_kind="option", option_index=0).status_code == 200

    again = answer(client, token, question_ids[0], answer_kind="option", option_index=1)
    assert again.status_code == 400
    assert again.json()["detail"]["code"] == "bad_request"
    assert again.json()["detail"]["message"] == "Already answered."
    assert row_count(Requirement, project_id=project_id) == 1


def test_bad_answers_are_rejected(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    question_id = question_ids[0]

    assert answer(client, token, question_id, answer_kind="option", option_index=5).status_code == 400
    assert answer(client, token, question_id, answer_kind="option", option_index=-1).status_code == 400
    assert answer(client, token, question_id, answer_kind="option").status_code == 400
    assert answer(client, token, question_id, answer_kind="custom").status_code == 400
    assert answer(client, token, question_id, answer_kind="custom", answer_text="   ").status_code == 400
    assert answer(client, token, question_id, answer_kind="bogus").status_code == 422
    assert answer(client, token, question_id, answer_kind="not_sure", extra_field=1).status_code == 422

    too_long = answer(client, token, question_id, answer_kind="custom", answer_text="a" * 1001)
    assert too_long.status_code == 413
    assert too_long.json()["detail"]["code"] == "too_large"

    # Nothing was saved by any of the bad answers
    assert row_count(Requirement, project_id=project_id) == 0
    assert row_count(Source, project_id=project_id, kind="client_answer") == 0

    # Exactly 1000 characters is fine
    assert answer(client, token, question_id, answer_kind="custom", answer_text="a" * 1000).status_code == 200


def test_question_must_belong_to_the_link_and_be_published(client, admin_headers):
    project_id, question_ids, token, _ = ready_project(client, admin_headers)
    draft_id = add_questions(project_id, 1)[0]  # a draft question of the same project
    other_project = make_project(client, admin_headers)
    other_question = add_questions(other_project, 1)[0]

    assert answer(client, token, draft_id, answer_kind="not_sure").status_code == 404
    assert answer(client, token, other_question, answer_kind="not_sure").status_code == 404
    assert answer(client, token, 999999, answer_kind="not_sure").status_code == 404


# ---------- Rate limit ----------
def test_the_61st_request_in_a_minute_gives_429(client, admin_headers):
    _, _, token, _ = ready_project(client, admin_headers)
    second_token = publish(client, admin_headers, make_project_with_questions(client, admin_headers))["link"]["token"]

    for _ in range(60):
        assert client.get("/c/" + token).status_code == 200
    response = client.get("/c/" + token)
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "rate_limited"

    # Another link is counted separately
    assert client.get("/c/" + second_token).status_code == 200


def make_project_with_questions(client, headers: dict) -> int:
    project_id = make_project(client, headers)
    add_questions(project_id)
    return project_id