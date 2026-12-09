from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import Flag, Project, Requirement, User
from schemas import FlagOut, FlagPatch, RequirementCreate, RequirementOut, RequirementPatch
from services.rules import validate_requirement_state

router = APIRouter()

# These fields can never be null, so an explicit null is refused
NOT_NULLABLE_FIELDS = ("text", "scope", "confirmation", "human_approved")


def get_project_requirement(db: Session, project: Project, requirement_id: int) -> Requirement:
    """Find a requirement inside this project, otherwise 404."""
    requirement = db.scalar(
        select(Requirement).where(Requirement.id == requirement_id, Requirement.project_id == project.id)
    )
    if requirement is None:
        raise DomainError(404, "not_found", "Requirement not found.")
    return requirement


@router.post("/projects/{project_id}/requirements", response_model=RequirementOut, status_code=201)
def create_requirement(
    project_id: int,
    body: RequirementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Requirement:
    """The freelancer adds a requirement by hand."""
    project = get_owned_project(db, user, project_id)
    text = body.text.strip()
    if not text:
        raise DomainError(400, "bad_request", "The requirement text is empty.")
    requirement = Requirement(
        project_id=project.id,
        text=text,
        priority=body.priority,
        origin="user_added",
        scope="undecided",
        confirmation="not_confirmed",
        human_approved=False,
    )
    db.add(requirement)
    db.commit()
    db.refresh(requirement)
    return requirement


@router.patch("/projects/{project_id}/requirements/{requirement_id}", response_model=RequirementOut)
def update_requirement(
    project_id: int,
    requirement_id: int,
    body: RequirementPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Requirement:
    """Change only the fields that were sent, then check the rules on the final state."""
    project = get_owned_project(db, user, project_id)
    requirement = get_project_requirement(db, project, requirement_id)

    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is None and field in NOT_NULLABLE_FIELDS:
            raise DomainError(400, "bad_request", field + " cannot be empty.")
        setattr(requirement, field, value)

    # Rule R1 is checked on the final state, BEFORE saving
    try:
        validate_requirement_state(requirement)
    except DomainError:
        db.rollback()
        raise

    db.commit()
    db.refresh(requirement)
    return requirement


@router.patch("/projects/{project_id}/flags/{flag_id}", response_model=FlagOut)
def update_flag(
    project_id: int,
    flag_id: int,
    body: FlagPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Flag:
    """Mark a flag open or resolved."""
    project = get_owned_project(db, user, project_id)
    flag = db.scalar(select(Flag).where(Flag.id == flag_id, Flag.project_id == project.id))
    if flag is None:
        raise DomainError(404, "not_found", "Flag not found.")
    flag.status = body.status
    db.commit()
    db.refresh(flag)
    return flag