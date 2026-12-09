from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from auth import get_current_user
from config import settings
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import Evidence, Flag, Question, Requirement, Source, User
from pipeline.analyse import run_analysis
from routers.projects import build_project_detail
from schemas import AnalyseRequest, ProjectDetail
from services.llm_log import count_llm_calls

router = APIRouter()


@router.post("/projects/{project_id}/analyse", response_model=ProjectDetail)
def analyse_project(
    project_id: int,
    body: AnalyseRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectDetail:
    """Run the analysis on one source and save requirements, evidence, flags and questions."""
    # 1. The project must be yours
    project = get_owned_project(db, user, project_id)

    # 2. The source must belong to this project
    source = db.get(Source, body.source_id)
    if source is None or source.project_id != project.id:
        raise DomainError(404, "not_found", "Source not found.")

    # 3. Rule R3: do not analyse twice unless replace is true
    existing = db.scalar(select(func.count()).select_from(Requirement).where(Requirement.project_id == project.id))
    if existing and not body.replace:
        raise DomainError(
            409, "already_analysed", "This project is already analysed. Send replace=true to analyse again."
        )

    # 4. Rule R13: stop when the project used up its AI calls
    if count_llm_calls(project.id) >= settings.MAX_LLM_CALLS_PER_PROJECT:
        raise DomainError(429, "llm_cap_reached", "This project reached its limit of AI calls.")

    # 5. Call the AI step. Nothing is saved yet, so a failure leaves no partial rows.
    today_iso = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    try:
        output = run_analysis(source.canonical_text, project.work_type, today_iso, project.id)
    except Exception:
        raise DomainError(502, "llm_failed", "The AI step failed. Please try again.")

    # 6. Save everything in ONE transaction
    try:
        if body.replace:
            # Delete old results (never versions). Evidence and DoD items go with their requirements.
            db.execute(delete(Flag).where(Flag.project_id == project.id))
            db.execute(delete(Question).where(Question.project_id == project.id))
            db.execute(delete(Requirement).where(Requirement.project_id == project.id))

        created: list[Requirement] = []
        for item in output.requirements:
            # Rule R2: client_said only when the quote was really found
            origin = item.origin
            if origin == "client_said" and item.match_type == "unverified":
                origin = "ai_inferred"
            requirement = Requirement(
                project_id=project.id,
                text=item.text,
                origin=origin,
                scope="undecided",
                confirmation="not_confirmed",
                human_approved=False,
            )
            db.add(requirement)
            created.append(requirement)
        db.flush()  # gives every requirement its id

        for requirement, item in zip(created, output.requirements):
            if item.quote.strip():
                found = item.match_type != "unverified"
                db.add(
                    Evidence(
                        requirement_id=requirement.id,
                        source_id=source.id,
                        start_offset=item.start_offset if found else None,
                        end_offset=item.end_offset if found else None,
                        quote=item.quote,
                        match_type=item.match_type,
                    )
                )

        for flag in output.flags:
            index = flag.requirement_index
            linked = created[index] if index is not None and 0 <= index < len(created) else None
            db.add(
                Flag(
                    project_id=project.id,
                    requirement_id=linked.id if linked else None,
                    source_id=source.id,
                    kind=flag.kind,
                    topic_id=flag.topic_id,
                    term=flag.term,
                    start_offset=flag.start_offset,
                    end_offset=flag.end_offset,
                    reason=flag.reason,
                    severity=flag.severity,
                    status="open",
                )
            )

        for question in output.questions:
            db.add(
                Question(
                    project_id=project.id,
                    topic_id=question.topic_id,
                    topic_label=question.topic_label,
                    text=question.text.model_dump(),
                    options=[option.model_dump() for option in question.options],
                    why_it_matters=question.why_it_matters.model_dump(),
                    glossary_terms=list(question.glossary_terms),
                    rank=question.rank,
                    status="draft",
                    answer_kind=None,
                    answer_text=None,
                )
            )

        # Save the detected work type only when the project's type was "other"
        if project.work_type == "other":
            project.work_type = output.work_type

        # Fill deadline fields only where they are still empty
        deadline = output.deadline
        if project.deadline_date is None and deadline.date_iso:
            try:
                project.deadline_date = date.fromisoformat(deadline.date_iso)
            except ValueError:
                pass
        if project.deadline_reason is None and deadline.reason:
            project.deadline_reason = deadline.reason
        if project.deadline_fixed is None:
            if deadline.fixed == "fixed":
                project.deadline_fixed = True
            elif deadline.fixed == "flexible":
                project.deadline_fixed = False

        db.commit()
    except Exception:
        db.rollback()
        raise

    db.expire_all()  # make sure the answer below reads fresh rows
    return build_project_detail(db, project)