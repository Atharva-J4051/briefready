import pytest

from pipeline.dod import generate_dod, lint_measurable


@pytest.mark.parametrize(
    "criterion,expected",
    [
        ("Home page loads in under 3 seconds on a 4G phone", True),
        ("Contact form sends an email to the owner", True),
        ("Looks modern", False),
        ("The design is clean and professional", False),
        ("Logo delivered as PNG and SVG", True),
        ("The page displays the company logo", True),
        ("The menu opens when clicked", True),
        ("The footer looks nice", False),
        ("The website is fast", False),
        ("The design is simple", False),
        ("The final report is delivered as report.pdf", True),
        ("The layout is beautiful", False),
        ("The page has 5 sections", True),
        ("The form works correctly", True),
        ("Deliver the source file to the client", True),
        ("The app supports 80 percent of users", True),
        ("The dashboard looks good", False),
    ],
)
def test_lint_measurable_examples(criterion, expected):
    assert lint_measurable(criterion, "") is expected


def test_fallback_when_model_fails(monkeypatch):
    class BrokenClient:
        def complete_json(self, **kwargs):
            raise RuntimeError("Gemini unavailable")

    monkeypatch.setattr(
        "pipeline.dod.get_llm_client",
        lambda: BrokenClient(),
    )

    result = generate_dod("Build a website", "website")

    assert len(result) == 1
    assert result[0].criterion == (
        "The client confirms in writing that this is delivered as described"
    )
    assert result[0].measurable is True
    assert result[0].needs_input is False


def test_truncates_to_four_criteria(monkeypatch):
    class FakeClient:
        def complete_json(self, **kwargs):
            return {
                "criteria": [
                    {
                        "criterion": f"Page {i} displays correctly",
                        "how_to_test": "Check whether it displays",
                        "measurable": False,
                        "needs_input": False,
                        "suggested_value": None,
                    }
                    for i in range(6)
                ]
            }

    monkeypatch.setattr(
        "pipeline.dod.get_llm_client",
        lambda: FakeClient(),
    )
    monkeypatch.setattr(
        "pipeline.dod.load_prompt",
        lambda *args, **kwargs: {
            "system": "test",
            "user": "test",
        },
    )

    result = generate_dod("Build a website", "website")

    assert len(result) == 4


def test_measurable_is_overridden_by_linter(monkeypatch):
    class FakeClient:
        def complete_json(self, **kwargs):
            return {
                "criteria": [
                    {
                        "criterion": "Looks modern",
                        "how_to_test": "Ask the client if it looks modern",
                        "measurable": True,
                        "needs_input": False,
                        "suggested_value": None,
                    },
                    {
                        "criterion": "Home page loads in 3 seconds",
                        "how_to_test": "Measure the loading time",
                        "measurable": False,
                        "needs_input": False,
                        "suggested_value": None,
                    },
                ]
            }

    monkeypatch.setattr(
        "pipeline.dod.get_llm_client",
        lambda: FakeClient(),
    )
    monkeypatch.setattr(
        "pipeline.dod.load_prompt",
        lambda *args, **kwargs: {
            "system": "test",
            "user": "test",
        },
    )

    result = generate_dod("Build a website", "website")

    assert result[0].measurable is False
    assert result[1].measurable is True
