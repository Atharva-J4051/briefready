from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from errors import DomainError
from inputs.redaction import redact
from models import ClientLink, Evidence, Flag, Project, Question, Requirement, Source
from pipeline.evidence import canonicalise
from schemas import AnswerOut

MAX_ANSWER_CHARS = 1000

# Questions the client can see
VISIBLE_STATUSES = ("published", "answered", "not_sure")


def question_progress(db: Session, project_id: int) -> tuple[int, int]:
    """Returns (answered, total) for the questions the client can see."""
    total = db.scalar(
        select(func.count())
        .select_from(Question)
        .where(Question.project_id == project_id, Question.status.in_(VISIBLE_STATUSES))
    )
    answered = db.scalar(
        select(func.count())
        .select_from(Question)
        .where(Question.project_id == project_id, Question.status == "answered")
    )
    return answered or 0, total or 0


def apply_answer(
    db: Session,
    link: ClientLink,
    question_id: int,
    answer_kind: Literal["option", "custom", "not_sure"],
    option_index: int | None,
    answer_text: str | None,
    lang: str | None,
) -> AnswerOut:
    """Rule R4: save one client answer. Everything is saved in one transaction."""
    if link.kind != "questions":
        raise DomainError(400, "bad_request", "This link cannot be used to answer questions.")

    # The question must belong to the link's project and be visible to the client
    question = db.scalar(select(Question).where(Question.id == question_id, Question.project_id == link.project_id))
    if question is None or question.status == "draft":
        raise DomainError(404, "not_found", "Question not found.")
    if question.status == "answered":
        raise DomainError(400, "bad_request", "Already answered.")

    project = db.get(Project, link.project_id)
    now = datetime.now(timezone.utc)

    # "Not sure": remember it, create nothing, leave the flags open
    if answer_kind == "not_sure":
        question.status = "not_sure"
        question.answer_kind = "not_sure"
        question.answer_text = None
        question.answered_at = now
        db.commit()
        answered, total = question_progress(db, project.id)
        return AnswerOut(answered=answered, total=total, question_status="not_sure")

    # Work out the text the client gave
    english_text: str | None = None  # used in the requirement text for option answers
    if answer_kind == "option":
        options = question.options or []
        if option_index is None or option_index < 0 or option_index >= len(options):
            raise DomainError(400, "bad_request", "option_index is out of range.")
        chosen = options[option_index]
        language = lang if lang in ("en", "hinglish") else project.language
        seen_text = chosen.get(language) or chosen.get("en") or ""
        english_text = chosen.get("en") or seen_text
    else:  # custom
        seen_text = answer_text or ""
        if len(seen_text) > MAX_ANSWER_CHARS:
            raise DomainError(413, "too_large", "The answer is longer than 1,000 characters.")
        if not seen_text.strip():
            raise DomainError(400, "bad_request", "The answer is empty.")

    # Hide private details first, then make the canonical copy
    result = redact(seen_text)
    canonical_text = canonicalise(result.redacted_text)

    source = Source(
        project_id=project.id,
        kind="client_answer",
        raw_text=seen_text,
        redacted_text=result.redacted_text,
        canonical_text=canonical_text,
        redaction_map=[item.model_dump() for item in result.replacements],
    )
    db.add(source)
    db.flush()

    answer_for_requirement = english_text if english_text is not None else canonical_text
    requirement = Requirement(
        project_id=project.id,
        text=question.topic_label + ": " + answer_for_requirement,
        origin="client_said",
        scope="undecided",
        confirmation="confirmed",
        confirmation_note="Answered by the client",  # so later edits pass rule R1
        human_approved=False,
    )
    db.add(requirement)
    db.flush()

    # One evidence row that covers the whole answer
    db.add(
        Evidence(
            requirement_id=requirement.id,
            source_id=source.id,
            start_offset=0,
            end_offset=len(canonical_text),  # Python str length = Unicode code points
            quote=canonical_text,
            match_type="exact",
        )
    )

    question.status = "answered"
    question.answer_kind = answer_kind
    question.answer_text = canonical_text
    question.answered_at = now

    # Every open flag about the same topic is now resolved
    db.execute(
        update(Flag)
        .where(Flag.project_id == project.id, Flag.topic_id == question.topic_id, Flag.status == "open")
        .values(status="resolved")
    )

    db.commit()
    answered, total = question_progress(db, project.id)
    return AnswerOut(answered=answered, total=total, question_status="answered")