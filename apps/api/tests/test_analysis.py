import pytest
from sqlalchemy import func, select

from config import settings
from db import SessionLocal
from models import Evidence, Flag, LlmCall, Project, Question, Requirement, Version
from pipeline.types import AnalysisOutput, DeadlineOut, FlagOut, I18n, QuestionOut, RequirementOut

SOURCE_TEXT = "Need a website for my shop. Deadline is 20 December."


def make_output(work_type: str = "website") -> AnalysisOutput:
    """A fixed fake AI answer. The real AI is never called in these tests."""
    return AnalysisOutput(
        work_type=work_type,
        client_language="en",
        requirements=[
            RequirementOut(
                text="A website for the shop",
                quote="Need a website for my shop.",
                origin="client_said",
                start_offset=0,
                end_offset=27,
                match_type="exact",
                checklist_ids=[],
            ),
            RequirementOut(
                text="An online payment page",
                quote="customers should pay online",
                origin="ai_inferred",
                start_offset=None,
                end_offset=None,
                match_type="unverified",
                checklist_ids=[],
            ),
        ],
        flags=[
            FlagOut(
                kind="missing",
                topic_id="pages",
                requirement_index=0,
                reason="The number of pages is not stated.",
                severity="high",
            )
        ],
        deadline=DeadlineOut(raw_phrase="20 December", date_iso="2026-12-20", reason="Shop opening", fixed="fixed"),
        budget_mention=None,
        questions=[
            QuestionOut(
                topic_id="pages",
                topic_label="Number of pages",
                text=I18n(en="How many pages do you need?", hinglish="Aapko kitne pages chahiye?"),
                options=[I18n(en="1 to 3 pages", hinglish="1 se 3 pages")],
                why_it_matters=I18n(en="It decides the price.", hinglish="Isse price decide hota hai."),
                glossary_terms=[],
                rank=1,
            )
        ],
    )


def patch_analysis(monkeypatch, output: AnalysisOutput | None = None, error: Exception | None = None) -> list:
    """Replace run_analysis with a fake. Returns the list of calls it received."""
    calls: list = []

    def fake_run_analysis(canonical_text, work_type_hint, today_iso, project_id=None):
        calls.append(
            {"canonical_text": canonical_text, "work_type_hint": work_type_hint, "today_iso": today_iso, "project_id": project_id}
        )
        if error is not None:
            raise error
        return output or make_output()

    monkeypatch.setattr("routers.analysis.run_analysis", fake_run_analysis)
    return calls


def setup_project(client, headers: dict, work_type: str = "other") -> tuple[int, int]:
    """Create a project with one text source. Returns (project_id, source_id)."""
    project = client.post(
        "/projects", json={"name": "Shop site", "work_type": work_type, "language": "en"}, headers=headers
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]
    source = client.post(
        "/projects/" + str(project_id) + "/sources/text", json={"raw_text": SOURCE_TEXT}, headers=headers
    )
    assert source.status_code == 201, source.text
    return project_id, source.json()["id"]


def analyse(client, headers: dict, project_id: int, source_id: int, replace: bool | None = None):
    body = {"source_id": source_id}
    if replace is not None:
        body["replace"] = replace
    return client.post("/projects/" + str(project_id) + "/analyse", json=body, headers=headers)


def count_rows(model, project_id: int | None = None) -> int:
    with SessionLocal() as db:
        statement = select(func.count()).select_from(model)
        if project_id is not None and hasattr(model, "project_id"):
            statement = statement.where(model.project_id == project_id)
        return db.scalar(statement)


# ---------- Rows are created ----------
def test_analyse_creates_all_rows(client, admin_headers, monkeypatch):
    calls = patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)

    response = analyse(client, admin_headers, project_id, source_id)
    assert response.status_code == 200, response.text
    body = response.json()

    # The AI step received the canonical text, the work type hint and today's date
    assert len(calls) == 1
    assert calls[0]["canonical_text"] == SOURCE_TEXT
    assert calls[0]["work_type_hint"] == "other"
    assert calls[0]["project_id"] == project_id
    assert len(calls[0]["today_iso"]) == 10

    # Requirements
    requirements = body["requirements"]
    assert len(requirements) == 2
    for requirement in requirements:
        assert requirement["scope"] == "undecided"
        assert requirement["confirmation"] == "not_confirmed"
        assert requirement["human_approved"] is False

    said, guessed = requirements
    assert said["origin"] == "client_said"
    assert len(said["evidence"]) == 1
    assert said["evidence"][0]["match_type"] == "exact"
    assert said["evidence"][0]["start_offset"] == 0
    assert said["evidence"][0]["end_offset"] == 27
    assert said["evidence"][0]["source_id"] == source_id

    # The guessed requirement keeps an UNVERIFIED evidence row with empty offsets
    assert guessed["origin"] == "ai_inferred"
    assert len(guessed["evidence"]) == 1
    assert guessed["evidence"][0]["match_type"] == "unverified"
    assert guessed["evidence"][0]["start_offset"] is None
    assert guessed["evidence"][0]["end_offset"] is None
    assert guessed["evidence"][0]["quote"] == "customers should pay online"

    # Flags and questions
    assert len(body["flags"]) == 1
    flag = body["flags"][0]
    assert flag["status"] == "open"
    assert flag["requirement_id"] == said["id"]
    assert flag["source_id"] == source_id
    assert flag["topic_id"] == "pages"
    assert len(body["questions"]) == 1
    question = body["questions"][0]
    assert question["status"] == "draft"
    assert question["answer_kind"] is None
    assert question["answer_text"] is None
    assert question["text"]["en"] == "How many pages do you need?"

    # Project fields: work type was "other", deadline was empty
    project = body["project"]
    assert project["work_type"] == "website"
    assert project["deadline_date"] == "2026-12-20"
    assert project["deadline_reason"] == "Shop opening"
    assert project["deadline_fixed"] is True


def test_existing_work_type_and_deadline_are_kept(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers, work_type="design")
    client.patch(
        "/projects/" + str(project_id),
        json={"deadline_date": "2026-11-01", "deadline_reason": "Own reason", "deadline_fixed": False},
        headers=admin_headers,
    )
    body = analyse(client, admin_headers, project_id, source_id).json()
    assert body["project"]["work_type"] == "design"
    assert body["project"]["deadline_date"] == "2026-11-01"
    assert body["project"]["deadline_reason"] == "Own reason"
    assert body["project"]["deadline_fixed"] is False


def test_client_said_without_found_quote_becomes_ai_inferred(client, admin_headers, monkeypatch):
    output = make_output()
    output.requirements[1] = RequirementOut(
        text="Something unproven",
        quote="not in the text",
        origin="client_said",
        match_type="unverified",
    )
    patch_analysis(monkeypatch, output=output)
    project_id, source_id = setup_project(client, admin_headers)
    body = analyse(client, admin_headers, project_id, source_id).json()
    assert body["requirements"][1]["origin"] == "ai_inferred"


# ---------- Second analysis and replace ----------
def test_second_analyse_gives_409(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)
    assert analyse(client, admin_headers, project_id, source_id).status_code == 200

    again = analyse(client, admin_headers, project_id, source_id)
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_analysed"
    assert count_rows(Requirement, project_id) == 2


def test_replace_true_works_and_keeps_versions(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)
    first = analyse(client, admin_headers, project_id, source_id).json()
    first_ids = {r["id"] for r in first["requirements"]}

    with SessionLocal() as db:
        db.add(Version(project_id=project_id, number=1, snapshot={"kept": True}, sha256="e" * 64))
        db.commit()

    again = analyse(client, admin_headers, project_id, source_id, replace=True)
    assert again.status_code == 200, again.text
    body = again.json()
    assert len(body["requirements"]) == 2  # not 4
    assert len(body["flags"]) == 1
    assert len(body["questions"]) == 1
    assert count_rows(Requirement, project_id) == 2  # old rows are gone, not added to
    assert count_rows(Evidence) == 2
    assert count_rows(Version, project_id) == 1  # versions are never deleted
    assert body["latest_version"]["number"] == 1


# ---------- Cap and failure ----------
def test_llm_cap_gives_429(client, admin_headers, monkeypatch):
    calls = patch_analysis(monkeypatch)
    monkeypatch.setattr(settings, "MAX_LLM_CALLS_PER_PROJECT", 2)
    project_id, source_id = setup_project(client, admin_headers)
    with SessionLocal() as db:
        for _ in range(2):
            db.add(LlmCall(project_id=project_id, prompt_name="analyse", prompt_version="v1", model="test"))
        db.commit()

    response = analyse(client, admin_headers, project_id, source_id)
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "llm_cap_reached"
    assert calls == []  # the AI was never called
    assert count_rows(Requirement, project_id) == 0


def test_llm_failure_gives_502_and_saves_nothing(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch, error=RuntimeError("secret internal detail"))
    project_id, source_id = setup_project(client, admin_headers)

    response = analyse(client, admin_headers, project_id, source_id)
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert detail["code"] == "llm_failed"
    assert detail["message"] == "The AI step failed. Please try again."
    assert "secret" not in response.text

    assert count_rows(Requirement, project_id) == 0
    assert count_rows(Evidence) == 0
    assert count_rows(Flag, project_id) == 0
    assert count_rows(Question, project_id) == 0


def test_failed_replace_keeps_the_old_results(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)
    assert analyse(client, admin_headers, project_id, source_id).status_code == 200

    patch_analysis(monkeypatch, error=RuntimeError("boom"))
    response = analyse(client, admin_headers, project_id, source_id, replace=True)
    assert response.status_code == 502
    assert count_rows(Requirement, project_id) == 2
    assert count_rows(Flag, project_id) == 1
    assert count_rows(Question, project_id) == 1


# ---------- Access rules ----------
def test_source_must_belong_to_the_project(client, admin_headers, monkeypatch):
    calls = patch_analysis(monkeypatch)
    project_id, _ = setup_project(client, admin_headers)
    _, other_project_source_id = setup_project(client, admin_headers)

    wrong_project = analyse(client, admin_headers, project_id, other_project_source_id)
    assert wrong_project.status_code == 404
    missing = analyse(client, admin_headers, project_id, 999999)
    assert missing.status_code == 404
    assert calls == []


def test_other_user_gets_404(client, admin_headers, other_headers, monkeypatch):
    calls = patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)
    response = analyse(client, other_headers, project_id, source_id)
    assert response.status_code == 404
    assert calls == []


def test_analyse_needs_login(client, admin_headers, monkeypatch):
    patch_analysis(monkeypatch)
    project_id, source_id = setup_project(client, admin_headers)
    response = client.post("/projects/" + str(project_id) + "/analyse", json={"source_id": source_id})
    assert response.status_code == 401