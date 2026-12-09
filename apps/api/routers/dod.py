from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from config import settings
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import DodItem, Project, Requirement, User
from pipeline.dod import generate_dod, lint_measurable
from schemas import DodCreate, DodItemOut, DodPatch
from services.llm_log import count_llm_calls

router = APIRouter()


def get_owned_requirement(db: Session, project: Project, requirement_id: int) -> Requirement:
    requirement = db.scalar(
        select(Requirement).where(Requirement.id == requirement_id, Requirement.project_id == project.id)
    )
    if requirement is None:
        raise DomainError(404, "not_found", "Requirement not found.")
    return requirement


def get_owned_dod(db: Session, project: Project, dod_id: int) -> DodItem:
    """Find a "done" check, but only when it belongs to a requirement of this project."""
    item = db.scalar(
        select(DodItem)
        .join(Requirement, DodItem.requirement_id == Requirement.id)
        .where(DodItem.id == dod_id, Requirement.project_id == project.id)
    )
    if item is None:
        raise DomainError(404, "not_found", "Done check not found.")
    return item


@router.post("/projects/{project_id}/dod/generate", response_model=list[DodItemOut])
def generate_dod_items(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[DodItemOut]:
    """Suggest "done" checks for every Included requirement that has none yet. They start unconfirmed."""
    project = get_owned_project(db, user, project_id)
    needing = [r for r in project.requirements if r.scope == "included" and not r.dod_items]
    if not needing:
        return []

    # Rule R13: stop when the project used up its AI calls
    if count_llm_calls(project.id) >= settings.MAX_LLM_CALLS_PER_PROJECT:
        raise DomainError(429, "llm_cap_reached", "This project reached its limit of AI calls.")

    created: list[DodItem] = []
    try:
        for requirement in needing:
            # Check again before each AI call. If the limit is reached half way, keep what is done.
            if created and count_llm_calls(project.id) >= settings.MAX_LLM_CALLS_PER_PROJECT:
                break
            for suggestion in generate_dod(requirement.text, project.work_type, project.id):
                item = DodItem(
                    requirement_id=requirement.id,
                    criterion=suggestion.criterion,
                    how_to_test=suggestion.how_to_test,
                    measurable=suggestion.measurable,
                    needs_input=suggestion.needs_input,
                    suggested_value=(suggestion.suggested_value or None) and suggestion.suggested_value[:200],
                    confirmed=False,
                )
                db.add(item)
                created.append(item)
        db.commit()
    except Exception:
        db.rollback()
        raise
    for item in created:
        db.refresh(item)
    return [DodItemOut.model_validate(item) for item in created]


@router.post("/projects/{project_id}/requirements/{requirement_id}/dod", response_model=DodItemOut, status_code=201)
def add_dod_item(
    project_id: int,
    requirement_id: int,
    body: DodCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DodItemOut:
    """The freelancer writes their own "done" check."""
    project = get_owned_project(db, user, project_id)
    requirement = get_owned_requirement(db, project, requirement_id)
    criterion = body.criterion.strip()
    if not criterion:
        raise DomainError(400, "bad_request", "The done check cannot be empty.")
    how_to_test = body.how_to_test.strip()

    item = DodItem(
        requirement_id=requirement.id,
        criterion=criterion,
        how_to_test=how_to_test,
        measurable=lint_measurable(criterion, how_to_test),  # worked out by code, never by the AI
        needs_input=False,
        suggested_value=None,
        confirmed=False,
    )
    try:
        db.add(item)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(item)
    return DodItemOut.model_validate(item)


@router.patch("/projects/{project_id}/dod/{dod_id}", response_model=DodItemOut)
def update_dod_item(
    project_id: int,
    dod_id: int,
    body: DodPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DodItemOut:
    """Edit or confirm a "done" check. 'measurable' is worked out again by code on every edit."""
    project = get_owned_project(db, user, project_id)
    item = get_owned_dod(db, project, dod_id)
    changes = body.model_dump(exclude_unset=True)

    # Only suggested_value may be set to null
    for name in ("criterion", "how_to_test", "confirmed", "needs_input"):
        if name in changes and changes[name] is None:
            raise DomainError(400, "bad_request", "The field " + name + " cannot be empty.")
    if "criterion" in changes and not changes["criterion"].strip():
        raise DomainError(400, "bad_request", "The done check cannot be empty.")

    try:
        if "criterion" in changes:
            item.criterion = changes["criterion"].strip()
        if "how_to_test" in changes:
            item.how_to_test = changes["how_to_test"].strip()
        if "confirmed" in changes:
            item.confirmed = changes["confirmed"]
        if "needs_input" in changes:
            item.needs_input = changes["needs_input"]
        if "suggested_value" in changes:
            value = changes["suggested_value"]
            item.suggested_value = value[:200] if value else None
        item.measurable = lint_measurable(item.criterion, item.how_to_test)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(item)
    return DodItemOut.model_validate(item)


@router.delete("/projects/{project_id}/dod/{dod_id}", status_code=204)
def delete_dod_item(
    project_id: int,
    dod_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    project = get_owned_project(db, user, project_id)
    item = get_owned_dod(db, project, dod_id)
    try:
        db.delete(item)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return Response(status_code=204)