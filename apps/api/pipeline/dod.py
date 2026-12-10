import json
import os
import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from pipeline.types import DodCriterionOut
from pipeline.prompt_loader import load_prompt
from pipeline.llm_client import get_llm_client


_here = Path(__file__).resolve()
ROOT_DIR = _here.parents[1] if (_here.parents[1] / "data").exists() else _here.parents[3]
TEMPLATE_FILE = ROOT_DIR / "data" / "dod_templates" / "templates.yaml"

FALLBACK = DodCriterionOut(
    criterion="The client confirms in writing that this is delivered as described",
    how_to_test="Send the result and ask the client to reply yes or no",
    measurable=True,
    needs_input=False,
    suggested_value=None,
)


def lint_measurable(criterion: str, how_to_test: str) -> bool:
    """Check whether a DoD criterion has an observable, testable outcome."""

    combined = f"{criterion} {how_to_test}"

    # A number followed by a unit, with up to two words in between,
    # or a percentage sign.
    units = (
        r"seconds?|secs?|ms|minutes?|hours?|days?|pages?|words?|"
        r"px|mb|kb|gb|percent|items|screens|fields|rounds?|"
        r"revisions?|times"
    )
    numeric_pattern = (
        rf"\b\d+(?:\.\d+)?(?:\s+\w+){{0,2}}\s*(?:{units}\b|%)"
    )
    if re.search(numeric_pattern, combined, re.IGNORECASE):
        return True

    # Explicit phrases that describe a verifiable test.
    test_phrases = (
        r"\byes\s+or\s+no\b",
        r"\byes/no\b",
        r"\bpass\s+or\s+fail\b",
        r"\bis\s+present\b",
        r"\bexists\b",
        r"\bappears\b",
        r"\bopens\b",
        r"\bworks\b",
        r"\bdisplays\b",
        r"\bsent\s+to\b",
        r"\bdelivered\s+as\b",
        r"\bsends\s+an\s+email\b",
    )
    if any(re.search(pattern, combined, re.IGNORECASE) for pattern in test_phrases):
        return True

    # A named deliverable provides a concrete item to verify.
    deliverables = (
        r"\.(?:pdf|png|jpg|svg|mp4|zip|docx)\b",
        r"\bsource\s+file\b",
        r"\bfigma\b",
        r"\bgithub\b",
    )
    if any(re.search(pattern, combined, re.IGNORECASE) for pattern in deliverables):
        return True

    return False


def _load_templates() -> list[dict]:
    """Load DoD templates; return an empty list when unavailable."""
    try:
        if not TEMPLATE_FILE.exists():
            return []

        with TEMPLATE_FILE.open("r", encoding="utf-8") as file:
            data = yaml.safe_load(file) or []

        if isinstance(data, dict):
            data = data.get("templates", [])

        return data if isinstance(data, list) else []
    except (OSError, yaml.YAMLError, TypeError):
        return []


def _fallback() -> list[DodCriterionOut]:
    return [FALLBACK.model_copy(deep=True)]


def generate_dod(
    requirement_text: str,
    work_type: str,
    project_id: int | None = None,
) -> list[DodCriterionOut]:
    """Generate up to four measurable DoD criteria. Never raises."""

    try:
        templates = _load_templates()
        requirement_lower = requirement_text.casefold()

        # Select at most three templates whose keywords occur in the requirement.
        matched_templates = []
        for template in templates:
            if not isinstance(template, dict):
                continue

            keywords = template.get("match_keywords", [])
            if not isinstance(keywords, list):
                continue

            if any(
                isinstance(keyword, str)
                and keyword.strip()
                and keyword.casefold() in requirement_lower
                for keyword in keywords
            ):
                matched_templates.append(template.get("criteria", []))

            if len(matched_templates) == 3:
                break

        input_json = json.dumps(
            {
                "requirement": requirement_text,
                "work_type": work_type,
                "templates": matched_templates,
            },
            ensure_ascii=False,
        )

        prompt = load_prompt("dod", "v1", input_json=input_json)

        response = get_llm_client().complete_json(
            prompt_name="dod",
            prompt_version="v1",
            system=prompt["system"],
            user=prompt["user"],
            model=os.getenv("MODEL_MAIN", "gemini-3.5-flash-lite"),
            max_tokens=1500,
            project_id=project_id,
        )

        raw_criteria = (
            response.get("criteria")
            if isinstance(response, dict)
            else None
        )

        if not isinstance(raw_criteria, list) or not 1 <= len(raw_criteria):
            return _fallback()

        if len(raw_criteria) > 4:
            raw_criteria = raw_criteria[:4]

        result = []

        for raw in raw_criteria:
            if not isinstance(raw, dict):
                return _fallback()

            criterion = raw.get("criterion")
            how_to_test = raw.get("how_to_test")

            if not isinstance(criterion, str) or not criterion.strip():
                return _fallback()
            if not isinstance(how_to_test, str) or not how_to_test.strip():
                return _fallback()

            result.append(
                DodCriterionOut(
                    criterion=criterion.strip(),
                    how_to_test=how_to_test.strip(),
                    measurable=lint_measurable(criterion, how_to_test),
                    needs_input=raw.get("needs_input", False),
                    suggested_value=raw.get("suggested_value"),
                )
            )

        return result if result else _fallback()

    except Exception:
        return _fallback()
