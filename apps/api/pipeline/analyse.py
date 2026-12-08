import os
from datetime import datetime
from typing import Literal

import dateparser
from pydantic import BaseModel, Field, ValidationError

from pipeline.checklists import load_checklist
from pipeline.evidence import locate_quote
from pipeline.llm_client import get_llm_client
from pipeline.prompt_loader import load_prompt, safe_client_text
from pipeline.types import (
    AnalysisOutput,
    DeadlineOut,
    FlagOut,
    RequirementOut,
)


VALID_WORK_TYPES = {
    "website", "app", "design", "video",
    "writing", "social", "data_entry", "other",
}

VALID_LANGUAGES = {"en", "hinglish", "hindi", "other"}


# Internal models used to validate the Gemini response.
class _Requirement(BaseModel):
    text: str
    quote: str = ""
    inferred: bool = False
    checklist_ids: list[str] = Field(default_factory=list)


class _AmbiguousTerm(BaseModel):
    term: str
    reason: str
    severity: Literal["high", "medium", "low"] = "medium"


class _Reference(BaseModel):
    term: str
    reason: str


class _Deadline(BaseModel):
    raw_phrase: str | None = None
    reason: str | None = None
    fixed: Literal["fixed", "flexible", "unknown"] = "unknown"


class _AnalysisResponse(BaseModel):
    work_type: str = "other"
    client_language: str = "other"
    requirements: list[_Requirement] = Field(default_factory=list)
    ambiguous_terms: list[_AmbiguousTerm] = Field(default_factory=list)
    references: list[_Reference] = Field(default_factory=list)
    deadline: _Deadline = Field(default_factory=_Deadline)
    budget_mention: str | None = None


def run_analysis(
    canonical_text: str,
    work_type_hint: str | None,
    today_iso: str,
    project_id: int | None = None,
) -> AnalysisOutput:

    # 1. Load the checklist.
    checklist = load_checklist(work_type_hint or "other")
    checklist_by_id = {item.id: item for item in checklist}
    valid_ids = set(checklist_by_id)

    checklist_text = "\n".join(
        f"{item.id}: {item.label}" for item in checklist
    )

    # 2. Load the analysis prompt.
    system, user = load_prompt(
        "analyse",
        "v1",
        work_type_hint=work_type_hint or "other",
        today=today_iso,
        checklist=checklist_text,
        client_text=safe_client_text(canonical_text),
    )

    # 3. Ask Gemini for structured analysis.
    model = os.getenv("MODEL_MAIN", "gemini-3.5-flash-lite")

    raw = get_llm_client().complete_json(
        prompt_name="analyse",
        prompt_version="v1",
        system=system,
        user=user,
        model=model,
        max_tokens=4096,
        project_id=project_id,
    )

    # 4. Validate the model response.
    if not isinstance(raw, dict):
        raise ValueError("Analysis response must be a JSON object")

    try:
        data = _AnalysisResponse.model_validate(raw)
    except ValidationError as exc:
        raise ValueError("Invalid analysis response") from exc

    work_type = (
        data.work_type
        if data.work_type in VALID_WORK_TYPES
        else "other"
    )

    if work_type_hint in VALID_WORK_TYPES - {"other"}:
        work_type = work_type_hint

    language = (
        data.client_language
        if data.client_language in VALID_LANGUAGES
        else "other"
    )

    # 5. Verify every requirement against the original text.
    requirements = []

    for item in data.requirements:
        match = locate_quote(canonical_text, item.quote)

        found = match.match_type != "unverified"
        origin = (
            "client_said"
            if not item.inferred and found
            else "ai_inferred"
        )

        requirements.append(
            RequirementOut(
                text=item.text,
                quote=item.quote,
                origin=origin,
                start_offset=match.start_offset if found else None,
                end_offset=match.end_offset if found else None,
                match_type=match.match_type,
                checklist_ids=[
                    cid for cid in item.checklist_ids
                    if cid in valid_ids
                ],
            )
        )

    # 6. Convert ambiguous terms into flags.
    flags = []

    for index, item in enumerate(data.ambiguous_terms, start=1):
        match = locate_quote(canonical_text, item.term)

        flags.append(
            FlagOut(
                kind="ambiguous",
                topic_id=f"amb_{index}",
                term=item.term,
                reason=item.reason,
                severity=item.severity,
                start_offset=match.start_offset,
                end_offset=match.end_offset,
            )
        )

    # 7. Convert references into flags.
    for index, item in enumerate(data.references, start=1):
        severity = (
            "high"
            if "everything" in item.reason.casefold()
            else "medium"
        )

        flags.append(
            FlagOut(
                kind="reference",
                topic_id=f"ref_{index}",
                term=item.term,
                reason=item.reason,
                severity=severity,
            )
        )

    # 8. Parse the deadline using today's date as the reference.
    deadline_data = data.deadline
    raw_phrase = deadline_data.raw_phrase
    date_iso = None

    blocked_words = {"urgent", "asap", "quickly", "jaldi"}

    if raw_phrase and raw_phrase.strip().casefold() not in blocked_words:
        try:
            relative_base = datetime.strptime(
                today_iso, "%Y-%m-%d"
            )

            parsed = dateparser.parse(
                raw_phrase,
                settings={
                    "TIMEZONE": "Asia/Kolkata",
                    "RETURN_AS_TIMEZONE_AWARE": True,
                    "PREFER_DATES_FROM": "future",
                    "RELATIVE_BASE": relative_base,
                },
            )

            if parsed:
                date_iso = parsed.date().isoformat()

        except (ValueError, TypeError, OverflowError):
            date_iso = None

    deadline = DeadlineOut(
        raw_phrase=raw_phrase,
        date_iso=date_iso,
        reason=deadline_data.reason,
        fixed=deadline_data.fixed,
    )

    if date_iso is None:
        flags.append(
            FlagOut(
                kind="missing",
                topic_id="deadline",
                severity="high",
                reason="The client gave no clear date.",
            )
        )

    # 9. Add missing flags for checklist items not covered
    # by confirmed client requirements.
    for item in checklist:
        if item.id == "deadline":
            continue

        covered = any(
            req.origin == "client_said"
            and item.id in req.checklist_ids
            for req in requirements
        )

        if not covered:
            flags.append(
                FlagOut(
                    kind="missing",
                    topic_id=item.id,
                    severity="high" if item.critical else "medium",
                    reason=f"The client has not stated the {item.label}.",
                )
            )

    # 10. Generate clarification questions if T4 is available.
    try:
        from pipeline.questions import generate_questions

        question_language = (
            "hinglish"
            if language in {"hinglish", "hindi"}
            else "en"
        )

        questions = generate_questions(
            requirements=requirements,
            flags=flags,
            checklist=checklist,
            language=question_language,
            project_id=project_id,
        )

    except ImportError:
        questions = []

    return AnalysisOutput(
        work_type=work_type,
        client_language=language,
        requirements=requirements,
        flags=flags,
        deadline=deadline,
        budget_mention=data.budget_mention,
        questions=questions,
    )
