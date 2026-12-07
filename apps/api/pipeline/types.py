
from typing import Literal

from pydantic import BaseModel, Field


WorkTypeLiteral = Literal[
    'website', 'app', 'design', 'video',
    'writing', 'social', 'data_entry', 'other'
]

MatchTypeLiteral = Literal['exact', 'approximate', 'unverified']


class I18n(BaseModel):
    en: str
    hinglish: str


class QuoteMatch(BaseModel):
    start_offset: int | None
    end_offset: int | None
    match_type: MatchTypeLiteral


class RequirementOut(BaseModel):
    text: str
    quote: str
    origin: Literal['client_said', 'ai_inferred']
    start_offset: int | None = None
    end_offset: int | None = None
    match_type: MatchTypeLiteral = 'unverified'
    checklist_ids: list[str] = Field(default_factory=list)


class FlagOut(BaseModel):
    kind: Literal['ambiguous', 'missing', 'reference']
    topic_id: str
    term: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    requirement_index: int | None = None
    reason: str
    severity: Literal['high', 'medium', 'low']


class DeadlineOut(BaseModel):
    raw_phrase: str | None = None
    date_iso: str | None = None
    reason: str | None = None
    fixed: Literal['fixed', 'flexible', 'unknown'] = 'unknown'


class QuestionOut(BaseModel):
    topic_id: str
    topic_label: str
    text: I18n
    options: list[I18n]
    why_it_matters: I18n
    glossary_terms: list[str] = Field(default_factory=list)
    rank: int


class AnalysisOutput(BaseModel):
    work_type: WorkTypeLiteral
    client_language: Literal['en', 'hinglish', 'hindi', 'other']
    requirements: list[RequirementOut]
    flags: list[FlagOut]
    deadline: DeadlineOut
    budget_mention: str | None = None
    questions: list[QuestionOut]


class DodCriterionOut(BaseModel):
    criterion: str
    how_to_test: str
    measurable: bool
    needs_input: bool = False
    suggested_value: str | None = None


class ApprovedItem(BaseModel):
    id: int
    text: str
    dod: list[str] = Field(default_factory=list)


class ChangeAskOut(BaseModel):
    ask_text: str
    label: Literal[
        'in_scope', 'new', 'contradicts',
        'clarification', 'needs_review'
    ]
    matched_requirement_id: int | None = None
    reason: str
    quote: str | None = None
    reply_draft: str


class ChecklistItem(BaseModel):
    id: str
    label: str
    critical: bool
    question: I18n
    options: list[I18n]
    client_provides: bool = False
    glossary_terms: list[str] = Field(default_factory=list)
