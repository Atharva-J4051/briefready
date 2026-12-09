from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from db import get_db
from errors import DomainError
from models import ClientLink, Project, Question
from schemas import AnswerCreate, AnswerOut, ClientLinkInfo, ClientQuestionOut, ClientQuestionsOut
from services.answers import VISIBLE_STATUSES, apply_answer, question_progress
from services.links import client_link_guard

router = APIRouter()


def require_questions_link(link: ClientLink) -> None:
    """Only links of kind 'questions' may use the question and answer routes."""
    if link.kind != "questions":
        raise DomainError(400, "bad_request", "This link cannot be used for questions.")


@router.get("/c/{token}", response_model=ClientLinkInfo)
def link_info(
    link: ClientLink = Depends(client_link_guard),
    db: Session = Depends(get_db),
) -> ClientLinkInfo:
    """Tell the client page what kind of link this is, and in which language to show it."""
    project = db.get(Project, link.project_id)
    return ClientLinkInfo(kind=link.kind, expires_at=link.expires_at, language=project.language)


@router.get("/c/{token}/questions", response_model=ClientQuestionsOut)
def list_client_questions(
    link: ClientLink = Depends(client_link_guard),
    db: Session = Depends(get_db),
) -> ClientQuestionsOut:
    """The published questions, with nothing else about the project."""
    require_questions_link(link)
    project = db.get(Project, link.project_id)
    questions = list(
        db.scalars(
            select(Question)
            .where(Question.project_id == link.project_id, Question.status.in_(VISIBLE_STATUSES))
            .order_by(Question.rank, Question.id)
        )
    )
    answered, total = question_progress(db, link.project_id)
    return ClientQuestionsOut(
        language=project.language,
        total=total,
        answered=answered,
        questions=[ClientQuestionOut.model_validate(question) for question in questions],
    )


@router.post("/c/{token}/answers", response_model=AnswerOut)
def answer_question(
    body: AnswerCreate,
    link: ClientLink = Depends(client_link_guard),
    db: Session = Depends(get_db),
) -> AnswerOut:
    """Save the client's answer to one question (rule R4)."""
    require_questions_link(link)
    return apply_answer(
        db,
        link,
        body.question_id,
        body.answer_kind,
        body.option_index,
        body.answer_text,
        body.lang,
    )