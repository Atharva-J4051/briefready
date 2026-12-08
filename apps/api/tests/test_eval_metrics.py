import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "eval"))

from run_eval import (
    evidence_metrics,
    gap_metrics,
    change_metrics,
    dod_metrics,
)
from pipeline.types import RequirementOut, DodCriterionOut


def test_evidence_metrics():
    requirements = [
        RequirementOut(
            text="A", quote="A", origin="client_said",
            match_type="exact",
        ),
        RequirementOut(
            text="B", quote="B", origin="ai_inferred",
            match_type="unverified",
        ),
    ]
    result = evidence_metrics(requirements)
    assert result["n"] == 2
    assert result["valid_share"] == 0.5
    assert result["ai_inferred_share"] == 0.5
    assert result["unverified_quotes"] == 1


def test_gap_metrics():
    examples = [
        {
            "id": "R01",
            "expected_missing": ["pages", "deadline"],
            "predicted_missing": ["pages", "budget"],
        }
    ]
    result = gap_metrics(examples)
    assert result["true_positives"] == 1
    assert result["false_positives"] == 1
    assert result["false_negatives"] == 1
    assert result["precision"] == 0.5
    assert result["recall"] == 0.5
    assert result["f1"] == 0.5


def test_gap_metrics_empty():
    result = gap_metrics([])
    assert result["n"] == 0
    assert result["f1"] == 0.0


def test_change_metrics():
    examples = [
        {
            "expected_label": "new",
            "predicted_label": "new",
            "expected_matched_id": None,
            "predicted_matched_id": None,
        },
        {
            "expected_label": "in_scope",
            "predicted_label": "needs_review",
            "expected_matched_id": 1,
            "predicted_matched_id": None,
        },
    ]
    result = change_metrics(examples)
    assert result["n"] == 2
    assert result["accuracy"] == 0.5
    assert result["matched_id_share"] == 0.5
    assert result["confusion"]["new"]["new"] == 1
    assert result["confusion"]["in_scope"]["needs_review"] == 1


def test_dod_metrics():
    criteria = [
        DodCriterionOut(
            criterion="Loads in 3 seconds",
            how_to_test="Check load time",
            measurable=True,
        ),
        DodCriterionOut(
            criterion="Looks modern",
            how_to_test="Ask client",
            measurable=False,
        ),
    ]
    result = dod_metrics(criteria)
    assert result["n"] == 2
    assert result["measurable_count"] == 1
    assert result["measurable_share"] == 0.5
