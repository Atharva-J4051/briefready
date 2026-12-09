from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import get_current_user
from db import get_db
from deps import get_owned_project
from errors import DomainError
from models import ClientLink, Question, User
from schemas import LinkWithToken, PublishOut, QuestionOut
from services.links import create_link

router = APIRouter()

MAX_PUBLISHED_QUESTIONS = 7
QUESTIONS_LINK_DAYS = 7
VISIBLE_STATUSES = ("published", "answered", "not_sure")


@router.post("/projects/{project_id}/questions/publish", response_model=PublishOut, status_code=201)
def publish_questions(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PublishOut:
    """Publish the draft questions and make a link the client can open without logging in."""
    project = get_owned_project(db, user, project_id)

    drafts = list(
        db.scalars(
            select(Question)
            .where(Question.project_id == project.id, Question.status == "draft")
            .order_by(Question.rank, Question.id)
        )
    )
    already_visible = list(
        db.scalars(select(Question).where(Question.project_id == project.id, Question.status.in_(VISIBLE_STATUSES)))
    )
    if not drafts and not already_visible:
        raise DomainError(400, "bad_request", "There are no questions to publish. Analyse a source first.")

    # Keep at most 7 questions, the most important ones (lowest rank number)
    for question in drafts[:MAX_PUBLISHED_QUESTIONS]:
        question.status = "published"

    # A new link every time. Old links stay valid until they are cancelled.
    link, token = create_link(db, project.id, "questions", None, QUESTIONS_LINK_DAYS)
    db.commit()
    db.refresh(link)

    visible = list(
        db.scalars(
            select(Question)
            .where(Question.project_id == project.id, Question.status.in_(VISIBLE_STATUSES))
            .order_by(Question.rank, Question.id)
        )
    )
    return PublishOut(
        link=LinkWithToken(
            id=link.id,
            kind="questions",
            token=token,  # shown only in this response
            url_path="/c/" + token,
            expires_at=link.expires_at,
        ),
        questions=[QuestionOut.model_validate(question) for question in visible],
    )


@router.post("/projects/{project_id}/links/{link_id}/revoke", status_code=204)
def revoke_link(
    project_id: int,
    link_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Cancel a client link. It stops working immediately."""
    project = get_owned_project(db, user, project_id)
    link = db.scalar(select(ClientLink).where(ClientLink.id == link_id, ClientLink.project_id == project.id))
    if link is None:
        raise DomainError(404, "not_found", "Link not found.")
    link.revoked = True
    db.commit()
    return Response(status_code=204)