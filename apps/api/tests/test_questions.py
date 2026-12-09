from types import SimpleNamespace

import pytest

from pipeline.types import (
    ChecklistItem,
    FlagOut,
    I18n,
    RequirementOut,
)
from pipeline.questions import generate_questions


def make_item(item_id, label=None):
    return ChecklistItem(
        id=item_id,
        label=label or item_id.title(),
        critical=True,
        question=I18n(
            en=f"What is your preference for {item_id}?",
            hinglish=f"{item_id} ke liye aapki kya preference hai?",
        ),
        options=[
            I18n(en="Option A", hinglish="Option A"),
            I18n(en="Option B", hinglish="Option B"),
        ],
    )


def make_flag(topic_id, kind="missing", severity="high", term=None):
    return FlagOut(
        kind=kind,
        topic_id=topic_id,
        term=term,
        reason=f"Please clarify {topic_id}.",
        severity=severity,
    )


def make_response(topic_ids, glossary=None):
    return {
        "questions": [
            {
                "topic_id": topic_id,
                "text": {
                    "en": f"What do you mean by {topic_id}?",
                    "hinglish": f"{topic_id} se aapka kya matlab hai?",
                },
                "options": [
                    {"en": "Option A", "hinglish": "Option A"},
                    {"en": "Option B", "hinglish": "Option B"},
                ],
                "why_it_matters": {
                    "en": "This helps clarify the requirement.",
                    "hinglish": "Isse requirement clear hoti hai.",
                },
                "glossary_terms": glossary or [],
            }
            for topic_id in topic_ids
        ]
    }


def mock_llm(monkeypatch, response):
    class FakeClient:
        def complete_json(self, **kwargs):
            return response

    monkeypatch.setattr(
        "pipeline.questions.get_llm_client",
        lambda: FakeClient(),
    )
    monkeypatch.setattr(
        "pipeline.questions.load_prompt",
        lambda *args, **kwargs: {
            "system": "test system",
            "user": "test user",
        },
    )


def test_ranking_order(monkeypatch):
    checklist = [
        make_item("missing_a"),
        make_item("missing_b"),
        make_item("missing_c"),
    ]

    flags = [
        make_flag("missing_c", severity="medium"),
        make_flag("amb_1", kind="ambiguous", severity="high", term="modern"),
        make_flag("missing_b", severity="high"),
        make_flag("missing_a", severity="high"),
    ]

    mock_llm(
        monkeypatch,
        make_response(["missing_a", "missing_b", "missing_c", "amb_1"]),
    )

    result = generate_questions([], flags, checklist, "en")

    assert [q.topic_id for q in result] == [
        "missing_a",
        "missing_b",
        "amb_1",
        "missing_c",
    ]
    assert [q.rank for q in result] == [1, 2, 3, 4]


def test_question_cap_of_seven(monkeypatch):
    flags = [
        make_flag(f"amb_{i}", kind="ambiguous", severity="medium", term=f"term{i}")
        for i in range(8)
    ]

    mock_llm(monkeypatch, make_response([f"amb_{i}" for i in range(8)]))

    result = generate_questions([], flags, [], "en")

    assert len(result) == 7
    assert [q.rank for q in result] == list(range(1, 8))


def test_unknown_topic_ids_are_dropped(monkeypatch):
    flags = [
        make_flag("amb_1", kind="ambiguous", severity="high", term="modern")
    ]

    mock_llm(
        monkeypatch,
        make_response(["amb_1", "unknown_topic"]),
    )

    result = generate_questions([], flags, [], "en")

    assert len(result) == 1
    assert result[0].topic_id == "amb_1"


def test_fallback_when_model_fails(monkeypatch):
    checklist = [make_item("deadline")]
    flags = [make_flag("deadline")]

    class BrokenClient:
        def complete_json(self, **kwargs):
            raise RuntimeError("Gemini unavailable")

    monkeypatch.setattr(
        "pipeline.questions.get_llm_client",
        lambda: BrokenClient(),
    )
    monkeypatch.setattr(
        "pipeline.questions.load_prompt",
        lambda *args, **kwargs: {
            "system": "test system",
            "user": "test user",
        },
    )

    result = generate_questions([], flags, checklist, "en")

    assert len(result) == 1
    assert result[0].topic_id == "deadline"
    assert result[0].text.en == checklist[0].question.en


def test_glossary_terms_are_filtered(monkeypatch):
    flags = [
        make_flag("amb_1", kind="ambiguous", severity="high", term="modern")
    ]

    mock_llm(
        monkeypatch,
        make_response(
            ["amb_1"],
            glossary=["responsive", "unknown term", "SEO", "fake"],
        ),
    )

    result = generate_questions([], flags, [], "en")

    assert result[0].glossary_terms == ["responsive", "SEO"]
