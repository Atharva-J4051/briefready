import pytest

from pipeline.change import check_change
from pipeline.types import ApprovedItem


@pytest.fixture
def approved_items():
    return [
        ApprovedItem(
            id=1,
            text="Build a website with a contact form",
            dod=["Contact form sends an email"],
        )
    ]


def setup_mock(monkeypatch, response):
    class FakeClient:
        def complete_json(self, **kwargs):
            return response

    monkeypatch.setattr(
        "pipeline.change.get_llm_client",
        lambda: FakeClient(),
    )
    monkeypatch.setattr(
        "pipeline.change.load_prompt",
        lambda *args, **kwargs: ("test", "test"),
    )


def test_valid_in_scope(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Keep the contact form",
            "label": "in_scope",
            "matched_requirement_id": 1,
            "reason": "Already approved",
            "quote": "Keep the contact form",
        }]
    })

    result = check_change(
        "Keep the contact form",
        approved_items,
        "",
        "en",
    )

    assert result[0].label == "in_scope"
    assert result[0].matched_requirement_id == 1
    assert result[0].quote == "Keep the contact form"


def test_invalid_matched_id_downgrades(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Keep the contact form",
            "label": "in_scope",
            "matched_requirement_id": 999,
            "reason": "Already approved",
            "quote": "Keep the contact form",
        }]
    })

    result = check_change(
        "Keep the contact form",
        approved_items,
        "",
        "en",
    )

    assert result[0].label == "needs_review"
    assert result[0].matched_requirement_id is None


def test_paraphrased_quote_downgrades(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Add a payment gateway",
            "label": "new",
            "matched_requirement_id": None,
            "reason": "New request",
            "quote": "Please add online payments",
        }]
    })

    result = check_change(
        "Please add a payment gateway",
        approved_items,
        "",
        "en",
    )

    assert result[0].label == "needs_review"
    assert result[0].quote is None


def test_contradicts_without_id_downgrades(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Remove the contact form",
            "label": "contradicts",
            "matched_requirement_id": None,
            "reason": "Conflicts with brief",
            "quote": "Remove the contact form",
        }]
    })

    result = check_change(
        "Remove the contact form",
        approved_items,
        "",
        "en",
    )

    assert result[0].label == "needs_review"


def test_no_asks_returns_fallback(monkeypatch, approved_items):
    setup_mock(monkeypatch, {"asks": []})

    result = check_change(
        "Please add a payment gateway",
        approved_items,
        "",
        "en",
    )

    assert len(result) == 1
    assert result[0].label == "needs_review"
    assert result[0].ask_text == "Please add a payment gateway"
    assert result[0].reason == (
        "The AI could not check this message. Please read it yourself."
    )
    assert result[0].quote is None


def test_polishing_failure_keeps_template(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Add a payment gateway",
            "label": "new",
            "matched_requirement_id": None,
            "reason": "New request",
            "quote": "Add a payment gateway",
        }]
    })

    monkeypatch.delenv("LLM_MOCK", raising=False)

    class BrokenClient:
        def complete_json(self, **kwargs):
            return {
                "asks": [{
                    "ask_text": "Add a payment gateway",
                    "label": "new",
                    "matched_requirement_id": None,
                    "reason": "New request",
                    "quote": "Add a payment gateway",
                }]
            }

        def complete_text(self, **kwargs):
            raise RuntimeError("Polishing failed")

    monkeypatch.setattr(
        "pipeline.change.get_llm_client",
        lambda: BrokenClient(),
    )

    result = check_change(
        "Add a payment gateway",
        approved_items,
        "",
        "en",
    )

    assert result[0].label == "new"
    assert result[0].reply_draft.startswith("Thanks for the idea!")


def test_hinglish_template(monkeypatch, approved_items):
    setup_mock(monkeypatch, {
        "asks": [{
            "ask_text": "Add a payment gateway",
            "label": "new",
            "matched_requirement_id": None,
            "reason": "New request",
            "quote": "Add a payment gateway",
        }]
    })

    monkeypatch.setenv("LLM_MOCK", "1")

    result = check_change(
        "Add a payment gateway",
        approved_items,
        "",
        "hinglish",
    )

    assert "Idea ke liye thanks!" in result[0].reply_draft
