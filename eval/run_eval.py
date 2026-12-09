import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "apps" / "api"
sys.path.insert(0, str(API_DIR))

from pipeline.evidence import canonicalise
from pipeline.analyse import run_analysis
from pipeline.dod import generate_dod
from pipeline.change import check_change
from pipeline.types import ApprovedItem


LABELS_FILE = ROOT / "eval" / "golden" / "labels.json"
REQUESTS_DIR = ROOT / "eval" / "golden" / "requests"
CHANGES_FILE = ROOT / "eval" / "golden" / "changes.json"
RESULTS_DIR = ROOT / "eval" / "results"

CHANGE_LABELS = [
    "in_scope", "new", "contradicts", "clarification", "needs_review"
]


# ---------- Pure metric functions ----------

def evidence_metrics(requirements):
    total = len(requirements)
    valid = sum(
        r.match_type in {"exact", "approximate"} for r in requirements
    )
    inferred = sum(r.origin == "ai_inferred" for r in requirements)
    unverified = sum(r.match_type == "unverified" for r in requirements)

    return {
        "n": total,
        "valid_share": valid / total if total else 0.0,
        "ai_inferred_share": inferred / total if total else 0.0,
        "unverified_quotes": unverified,
    }


def gap_metrics(examples):
    tp = fp = fn = 0
    per_request = []

    for example in examples:
        expected = set(example["expected_missing"])
        predicted = set(example["predicted_missing"])

        current_tp = len(expected & predicted)
        current_fp = len(predicted - expected)
        current_fn = len(expected - predicted)

        tp += current_tp
        fp += current_fp
        fn += current_fn

        per_request.append({
            "id": example["id"],
            "false_positives": sorted(predicted - expected),
            "false_negatives": sorted(expected - predicted),
        })

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return {
        "n": len(examples),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "per_request": per_request,
    }


def change_metrics(examples):
    confusion = {
        expected: {predicted: 0 for predicted in CHANGE_LABELS}
        for expected in CHANGE_LABELS
    }

    correct = 0
    matched = 0

    for example in examples:
        expected = example["expected_label"]
        predicted = example["predicted_label"]

        if expected not in CHANGE_LABELS or predicted not in CHANGE_LABELS:
            continue

        confusion[expected][predicted] += 1
        correct += expected == predicted
        matched += (
            example["expected_matched_id"]
            == example["predicted_matched_id"]
        )

    n = sum(sum(row.values()) for row in confusion.values())

    return {
        "n": n,
        "accuracy": correct / n if n else 0.0,
        "matched_id_share": matched / n if n else 0.0,
        "confusion": confusion,
    }


def dod_metrics(criteria):
    total = len(criteria)
    measurable = sum(bool(item.measurable) for item in criteria)

    return {
        "n": total,
        "measurable_count": measurable,
        "measurable_share": measurable / total if total else 0.0,
    }


# ---------- Evaluation ----------

def load_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()

    if args.mock:
        os.environ["LLM_MOCK"] = "1"

    labels = load_json(LABELS_FILE, {})
    changes = load_json(CHANGES_FILE, [])

    if not isinstance(labels, dict):
        raise ValueError("labels.json must contain an object keyed by request id")
    if not isinstance(changes, list):
        raise ValueError("changes.json must contain a list")

    request_files = sorted(REQUESTS_DIR.glob("*.txt"))
    if args.limit is not None:
        request_files = request_files[:max(0, args.limit)]

    evidence_requirements = []
    gap_examples = []
    dod_criteria = []
    change_examples = []
    errors = []

    real_count = 0
    synthetic_count = 0
    expected_requirement_count = 0

    today = datetime.now().astimezone().date().isoformat()

    for path in request_files:
        request_id = path.stem
        label = labels.get(request_id)

        if not isinstance(label, dict):
            errors.append({
                "id": request_id,
                "stage": "labels",
                "error": "Missing or invalid labels entry",
            })
            continue

        source = label.get("source")
        if source == "real":
            real_count += 1
        elif source == "synthetic":
            synthetic_count += 1

        try:
            original_text = path.read_text(encoding="utf-8")
            canonical_text = canonicalise(original_text)

            result = run_analysis(
                canonical_text,
                label.get("work_type", "other"),
                today,
            )

            evidence_requirements.extend(result.requirements)

            gap_examples.append({
                "id": request_id,
                "expected_missing": label.get("expected_missing", []),
                "predicted_missing": [
                    flag.topic_id
                    for flag in result.flags
                    if flag.kind == "missing"
                ],
            })

        except Exception as exc:
            errors.append({
                "id": request_id,
                "stage": "analysis",
                "error": str(exc),
            })
            continue

        expected_texts = label.get("expected_requirements", [])
        if isinstance(expected_texts, list):
            for requirement in expected_texts:
                if expected_requirement_count >= 20:
                    break
                if not isinstance(requirement, str) or not requirement.strip():
                    continue

                expected_requirement_count += 1
                try:
                    dod_criteria.extend(
                        generate_dod(
                            requirement,
                            label.get("work_type", "other"),
                        )
                    )
                except Exception as exc:
                    errors.append({
                        "id": request_id,
                        "stage": "dod",
                        "requirement": requirement,
                        "error": str(exc),
                    })

    for change in changes:
        if not isinstance(change, dict):
            errors.append({
                "id": "unknown",
                "stage": "change",
                "error": "Invalid change example",
            })
            continue

        change_id = change.get("id", "unknown")

        try:
            approved_items = [
                ApprovedItem(**item)
                for item in change.get("approved_items", [])
            ]

            asks = check_change(
                message_text=change["message"],
                approved_items=approved_items,
                recent_context="",
                language=change.get("language", "en"),
            )

            first = asks[0] if asks else None

            change_examples.append({
                "id": change_id,
                "expected_label": change["expected_label"],
                "predicted_label": first.label if first else "needs_review",
                "expected_matched_id": change.get("expected_matched_id"),
                "predicted_matched_id": (
                    first.matched_requirement_id if first else None
                ),
            })

        except Exception as exc:
            errors.append({
                "id": change_id,
                "stage": "change",
                "error": str(exc),
            })

    evidence = evidence_metrics(evidence_requirements)
    gaps = gap_metrics(gap_examples)
    change = change_metrics(change_examples)
    dod = dod_metrics(dod_criteria)

    report = {
        "sentence": (
            "Small-sample results from the team's own test set; "
            "real and synthetic examples are counted separately."
        ),
        "examples": {
            "requests_evaluated": len(request_files),
            "real": real_count,
            "synthetic": synthetic_count,
            "changes_evaluated": len(change_examples),
        },
        "metrics": {
            "evidence": evidence,
            "gaps": gaps,
            "change_detection": change,
            "dod_quality": dod,
        },
        "errors": errors,
        "error_count": len(errors),
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    json_path = RESULTS_DIR / f"results_{timestamp}.json"
    md_path = RESULTS_DIR / f"results_{timestamp}.md"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        report["sentence"],
        "",
        f"Requests evaluated: {len(request_files)}",
        f"Real examples: {real_count}",
        f"Synthetic examples: {synthetic_count}",
        f"Pipeline exceptions: {len(errors)}",
        "",
        "## Evidence validity",
        "",
        "| n | Exact/approximate share | AI-inferred share | Unverified quotes |",
        "|---:|---:|---:|---:|",
        f"| {evidence['n']} | {evidence['valid_share']:.3f} | "
        f"{evidence['ai_inferred_share']:.3f} | {evidence['unverified_quotes']} |",
        "",
        "## Gap finding",
        "",
        "| n | Precision | Recall | F1 |",
        "|---:|---:|---:|---:|",
        f"| {gaps['n']} | {gaps['precision']:.3f} | "
        f"{gaps['recall']:.3f} | {gaps['f1']:.3f} |",
        "",
        "### Per-request false positives and false negatives",
        "",
        "| Request | False positives | False negatives |",
        "|---|---|---|",
    ]

    for item in gaps["per_request"]:
        lines.append(
            f"| {item['id']} | {', '.join(item['false_positives']) or '-'} "
            f"| {', '.join(item['false_negatives']) or '-'} |"
        )

    lines += [
        "",
        "## Change detection",
        "",
        "| n | First-label accuracy | Matched-ID share |",
        "|---:|---:|---:|",
        f"| {change['n']} | {change['accuracy']:.3f} | "
        f"{change['matched_id_share']:.3f} |",
        "",
        "### Confusion table (rows = expected, columns = predicted)",
        "",
        "| Expected / Predicted | " + " | ".join(CHANGE_LABELS) + " |",
        "|---|" + "---:|" * len(CHANGE_LABELS),
    ]

    for expected in CHANGE_LABELS:
        values = [str(change["confusion"][expected][p]) for p in CHANGE_LABELS]
        lines.append("| " + expected + " | " + " | ".join(values) + " |")

    lines += [
        "",
        "## DoD quality",
        "",
        "| n criteria | Measurable criteria | Measurable share |",
        "|---:|---:|---:|",
        f"| {dod['n']} | {dod['measurable_count']} | "
        f"{dod['measurable_share']:.3f} |",
        "",
        "## Exceptions",
        "",
    ]

    if errors:
        for error in errors:
            lines.append(
                f"- **{error['id']} / {error['stage']}:** {error['error']}"
            )
    else:
        lines.append("No pipeline exceptions recorded.")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Markdown report: {md_path}")
    print(f"JSON report:     {json_path}")
    print(f"Requests: {len(request_files)} | Errors: {len(errors)}")


if __name__ == "__main__":
    run()
