from sqlalchemy import select
from sqlalchemy.orm import Session

from errors import DomainError
from models import Project, User


def get_owned_project(db: Session, user: User, project_id: int) -> Project:
    """Return the project if it belongs to this user, otherwise raise a 404.

    A project owned by someone else gives the same 404 as a missing one,
    so nobody can find out which project ids exist.
    """
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    if project is None:
        raise DomainError(404, "not_found", "Project not found.")
    return project
