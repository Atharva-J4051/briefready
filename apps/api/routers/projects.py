from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import Project, User, utcnow
from schemas import (
    ClientLinkSummary,
    FlagOut,
    ProjectCreate,
    ProjectDetail,
    ProjectOut,
    ProjectPatch,
    QuestionOut,
    RequirementOut,
    RevisionCounts,
    SourceOut,
    VersionSummary,
)

router = APIRouter()

# These fields can never be empty, so an explicit null is refused
NOT_NULLABLE_FIELDS = ("name", "work_type", "language", "revisions_included")


def build_project_detail(db: Session, project: Project) -> ProjectDetail:
    """Collect everything about a project into one ProjectDetail answer."""
    versions = list(project.versions)  # already ordered by number
    latest_version = versions[-1] if versions else None

    # Rule R8: the approved version is the latest one that an approver has confirmed
    approved_version_number = None
    for version in reversed(versions):
        if any(c.is_approver for c in version.confirmations):
            approved_version_number = version.number
            break

    return ProjectDetail(
        project=ProjectOut.model_validate(project),
        sources=[SourceOut.model_validate(s) for s in project.sources],
        requirements=[RequirementOut.model_validate(r) for r in project.requirements],
        flags=[FlagOut.model_validate(f) for f in project.flags],
        questions=[QuestionOut.model_validate(q) for q in project.questions],
        latest_version=VersionSummary.model_validate(latest_version) if latest_version else None,
        approved_version_number=approved_version_number,
        revisions=RevisionCounts(included=project.revisions_included, used=len(project.revisions)),
        links=[ClientLinkSummary.model_validate(link) for link in project.client_links],
    )


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    body: ProjectCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    """Create a new project for the logged-in user."""
    project = Project(
        user_id=user.id,
        name=body.name,
        work_type=body.work_type,
        language=body.language,
        revisions_included=body.revisions_included,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Project]:
    """List only this user's active projects, newest first."""
    statement = (
        select(Project)
        .where(Project.user_id == user.id, Project.deleted_at.is_(None))
        .order_by(Project.created_at.desc(), Project.id.desc())
    )
    return list(db.scalars(statement))


@router.get("/projects/bin", response_model=list[ProjectOut])
def list_bin_projects(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Project]:
    """List only this user's binned projects, most recently binned first."""
    statement = (
        select(Project)
        .where(Project.user_id == user.id, Project.deleted_at.is_not(None))
        .order_by(Project.deleted_at.desc(), Project.id.desc())
    )
    return list(db.scalars(statement))


@router.get("/projects/{project_id}", response_model=ProjectDetail)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectDetail:
    """Full details of one project (404 if it is not yours)."""
    project = get_owned_project(db, user, project_id)
    return build_project_detail(db, project)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    body: ProjectPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    """Change only the fields that were sent."""
    project = get_owned_project(db, user, project_id)
    for field in body.model_fields_set:
        value = getattr(body, field)
        if value is None and field in NOT_NULLABLE_FIELDS:
            raise DomainError(400, "bad_request", field + " cannot be empty.")
        if field == "payment_terms" and value is not None:
            value = value.model_dump()  # store as plain JSON
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project


@router.post("/projects/{project_id}/bin", response_model=ProjectOut)
def move_project_to_bin(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    """Move an owned project into the bin (soft delete)."""
    project = get_owned_project(db, user, project_id)
    if project.deleted_at is None:
        project.deleted_at = utcnow()
        db.commit()
        db.refresh(project)
    return project


@router.post("/projects/{project_id}/restore", response_model=ProjectOut)
def restore_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    """Restore an owned project from the bin back to active projects."""
    project = get_owned_project(db, user, project_id)
    if project.deleted_at is not None:
        project.deleted_at = None
        db.commit()
        db.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Delete the project and every row under it."""
    project = get_owned_project(db, user, project_id)
    db.delete(project)
    db.commit()
    return Response(status_code=204)