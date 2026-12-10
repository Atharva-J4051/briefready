from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

# ---------- Shared value types (contract 6.2) ----------
WorkType = Literal["website", "app", "design", "video", "writing", "social", "data_entry", "other"]
Language = Literal["en", "hinglish"]
Scope = Literal["included", "excluded", "undecided"]
Confirmation = Literal["confirmed", "not_confirmed"]
Origin = Literal["client_said", "ai_inferred", "user_added"]
MatchType = Literal["exact", "approximate", "unverified"]
Severity = Literal["high", "medium", "low"]
ChangeLabel = Literal["in_scope", "new", "contradicts", "clarification", "needs_review"]
Priority = Literal["must", "should", "could"]
ConfirmStatus = Literal["confirmed", "confirmed_by_someone_else_awaiting_approver"]


class Out(BaseModel):
    """Base for response models: can be built from database rows."""

    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    """Base for request bodies: unknown fields are rejected (422)."""

    model_config = ConfigDict(extra="forbid")


class I18n(Out):
    en: str
    hinglish: str


# ---------- Payment terms ----------
class Milestone(In):
    label: str
    percent: float | None = None
    requirement_ids: list[int] = []


class PaymentTerms(In):
    advance_percent: float | None = None
    milestones: list[Milestone] = []
    acceptance_window_days: int | None = None
    payment_due_days: int | None = None
    udyam_registered: Literal["yes", "no", "not_sure"] | None = None


# ---------- Responses ----------
class ProjectOut(Out):
    id: int
    name: str
    work_type: WorkType
    language: Language
    deadline_date: date | None
    deadline_reason: str | None
    deadline_fixed: bool | None
    budget_paise: int | None
    revisions_included: int
    approver_name: str | None
    payment_terms: PaymentTerms | None
    deleted_at: datetime | None = None
    created_at: datetime


class SourceOut(Out):
    id: int
    project_id: int
    kind: Literal["text", "whatsapp", "change_message", "client_answer"]
    redacted_text: str
    canonical_text: str
    created_at: datetime


class EvidenceOut(Out):
    id: int
    source_id: int
    start_offset: int | None
    end_offset: int | None
    quote: str
    match_type: MatchType


class DodItemOut(Out):
    id: int
    requirement_id: int
    criterion: str
    how_to_test: str
    measurable: bool
    needs_input: bool
    suggested_value: str | None
    confirmed: bool


class RequirementOut(Out):
    id: int
    project_id: int
    text: str
    scope: Scope
    confirmation: Confirmation
    confirmation_note: str | None
    origin: Origin
    human_approved: bool
    approval_note: str | None
    priority: Priority | None
    evidence: list[EvidenceOut]
    dod_items: list[DodItemOut]
    created_at: datetime


class FlagOut(Out):
    id: int
    project_id: int
    requirement_id: int | None
    source_id: int | None
    kind: Literal["ambiguous", "missing", "reference"]
    topic_id: str
    term: str | None
    start_offset: int | None
    end_offset: int | None
    reason: str
    severity: Severity
    status: Literal["open", "resolved"]


class QuestionOut(Out):
    id: int
    project_id: int
    topic_id: str
    topic_label: str
    text: I18n
    options: list[I18n]
    why_it_matters: I18n
    glossary_terms: list[str]
    rank: int
    status: Literal["draft", "published", "answered", "not_sure"]
    answer_kind: Literal["option", "custom", "not_sure"] | None
    answer_text: str | None
    answered_at: datetime | None


class ClientQuestionOut(Out):
    id: int
    text: I18n
    options: list[I18n]
    why_it_matters: I18n
    glossary_terms: list[str]
    status: Literal["published", "answered", "not_sure"]
    answer_kind: Literal["option", "custom", "not_sure"] | None
    answer_text: str | None


class ConfirmationOut(Out):
    id: int
    confirmed_by_name: str
    is_approver: bool
    confirmed_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def status(self) -> ConfirmStatus:
        return "confirmed" if self.is_approver else "confirmed_by_someone_else_awaiting_approver"


class VersionSummary(Out):
    id: int
    number: int
    sha256: str
    created_at: datetime
    confirmations: list[ConfirmationOut]


class ClientLinkSummary(Out):
    id: int
    kind: Literal["questions", "confirm"]
    expires_at: datetime
    revoked: bool


class RevisionCounts(Out):
    included: int
    used: int


class ProjectDetail(Out):
    project: ProjectOut
    sources: list[SourceOut]
    requirements: list[RequirementOut]
    flags: list[FlagOut]
    questions: list[QuestionOut]
    latest_version: VersionSummary | None
    approved_version_number: int | None
    revisions: RevisionCounts
    links: list[ClientLinkSummary]


# ---------- Snapshot (the frozen version) ----------
class SnapshotDeadline(Out):
    date_iso: str | None
    reason: str | None
    fixed: bool | None


class SnapshotProject(Out):
    name: str
    work_type: WorkType
    language: Language
    deadline: SnapshotDeadline
    budget_paise: int | None
    revisions_included: int
    approver_name: str
    payment_terms: PaymentTerms | None


class SnapshotDod(Out):
    criterion: str
    how_to_test: str


class SnapshotIncluded(Out):
    requirement_id: int
    text: str
    origin: Origin
    quote: str | None
    dod: list[SnapshotDod]


class SnapshotRef(Out):
    requirement_id: int
    text: str


class Snapshot(Out):
    schema_version: Literal[1]
    project: SnapshotProject
    included: list[SnapshotIncluded]
    excluded: list[SnapshotRef]
    undecided: list[SnapshotRef]
    frozen_at: str


class GateWarning(Out):
    code: str
    message: str


class LinkWithToken(Out):
    id: int
    kind: Literal["questions", "confirm"]
    token: str
    url_path: str
    expires_at: datetime


class FinaliseResult(Out):
    version: VersionSummary
    snapshot: Snapshot
    brief_markdown: str
    warnings: list[GateWarning]
    confirm_link: LinkWithToken


class VersionDetail(Out):
    version: VersionSummary
    snapshot: Snapshot
    brief_markdown: str


class ConfirmationView(Out):
    version_number: int
    sha256: str
    approver_name: str
    snapshot: Snapshot
    status: Literal["pending", "confirmed", "confirmed_by_someone_else_awaiting_approver"]
    disclaimer: str


class ChangeRequestOut(Out):
    id: int
    project_id: int
    source_id: int
    ask_text: str
    label: ChangeLabel
    matched_requirement_id: int | None
    reason: str
    quote: str | None
    reply_draft: str
    status: Literal["open", "accepted", "dismissed"]
    created_at: datetime


class ChangeCheckOut(Out):
    source_id: int
    version_number: int
    asks: list[ChangeRequestOut]


class ChangeAcceptOut(Out):
    change: ChangeRequestOut
    requirement: RequirementOut


class PublishOut(Out):
    link: LinkWithToken
    questions: list[QuestionOut]


class ClientLinkInfo(Out):
    kind: Literal["questions", "confirm"]
    expires_at: datetime
    language: Language


class ClientQuestionsOut(Out):
    language: Language
    total: int
    answered: int
    questions: list[ClientQuestionOut]


class AnswerOut(Out):
    answered: int
    total: int
    question_status: str


class ConfirmOut(Out):
    status: ConfirmStatus
    version_number: int
    sha256: str
    confirmed_at: datetime


class RevisionCreated(Out):
    round_number: int
    used: int
    included: int
    remaining: int


class RevisionRound(Out):
    round_number: int
    note: str
    logged_at: datetime


class RevisionsOut(Out):
    included: int
    used: int
    rounds: list[RevisionRound]


class Replacement(Out):
    token: str
    type: str
    original: str


class WhatsAppPreviewOut(Out):
    participants: list[str]
    message_count: int
    skipped_count: int
    preview_text: str
    replacements: list[Replacement]


class TokenOut(Out):
    access_token: str
    token_type: str = "bearer"


class HealthOut(Out):
    status: str = "ok"


# ---------- Request bodies (contract 6.3) ----------
class LoginRequest(In):
    email: str
    password: str


class ProjectCreate(In):
    name: str = Field(min_length=1, max_length=200)
    work_type: WorkType
    language: Language
    revisions_included: int = Field(default=2, ge=0, le=50)


class ProjectPatch(In):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    work_type: WorkType | None = None
    language: Language | None = None
    deadline_date: date | None = None
    deadline_reason: str | None = None
    deadline_fixed: bool | None = None
    budget_paise: int | None = Field(default=None, ge=0)
    revisions_included: int | None = Field(default=None, ge=0, le=50)
    approver_name: str | None = None
    payment_terms: PaymentTerms | None = None


class TextSourceCreate(In):
    # Size limits (R12) are checked in the router so they return 413, not 422
    raw_text: str
    extra_hide: list[str] | None = None


class AnalyseRequest(In):
    source_id: int
    replace: bool = False


class RequirementCreate(In):
    text: str = Field(min_length=1)
    priority: Priority | None = None


class RequirementPatch(In):
    text: str | None = Field(default=None, min_length=1)
    scope: Scope | None = None
    confirmation: Confirmation | None = None
    confirmation_note: str | None = None
    human_approved: bool | None = None
    approval_note: str | None = None
    priority: Priority | None = None


class FlagPatch(In):
    status: Literal["open", "resolved"]


class AnswerCreate(In):
    question_id: int
    answer_kind: Literal["option", "custom", "not_sure"]
    option_index: int | None = None
    answer_text: str | None = None
    lang: Language | None = None


class DodCreate(In):
    criterion: str = Field(min_length=1)
    how_to_test: str


class DodPatch(In):
    criterion: str | None = Field(default=None, min_length=1)
    how_to_test: str | None = None
    confirmed: bool | None = None
    suggested_value: str | None = None
    needs_input: bool | None = None


class ConfirmCreate(In):
    name: str = Field(min_length=1, max_length=100)
    is_approver: bool


class ChangeCheckRequest(In):
    # Size limit (R12) is checked in the router so it returns 413
    message_text: str
    recent_context: str | None = None


class RevisionCreate(In):
    note: str