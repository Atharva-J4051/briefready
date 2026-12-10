from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from db import Base

# ---------- Allowed values (from contract 6.2) ----------
WORK_TYPES = ("website", "app", "design", "video", "writing", "social", "data_entry", "other")
LANGUAGES = ("en", "hinglish")
SCOPES = ("included", "excluded", "undecided")
CONFIRMATIONS = ("confirmed", "not_confirmed")
ORIGINS = ("client_said", "ai_inferred", "user_added")
MATCH_TYPES = ("exact", "approximate", "unverified")
SEVERITIES = ("high", "medium", "low")
CHANGE_LABELS = ("in_scope", "new", "contradicts", "clarification", "needs_review")
PRIORITIES = ("must", "should", "could")
SOURCE_KINDS = ("text", "whatsapp", "change_message", "client_answer")
FLAG_KINDS = ("ambiguous", "missing", "reference")
FLAG_STATUSES = ("open", "resolved")
QUESTION_STATUSES = ("draft", "published", "answered", "not_sure")
ANSWER_KINDS = ("option", "custom", "not_sure")
LINK_KINDS = ("questions", "confirm")
CHANGE_STATUSES = ("open", "accepted", "dismissed")


def one_of(column: str, values: tuple[str, ...]) -> str:
    """Build SQL text like: kind IN ('a', 'b')."""
    return column + " IN (" + ", ".join("'" + v + "'" for v in values) + ")"


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """A datetime that always comes back as UTC (SQLite forgets time zones otherwise)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


# ---------- Tables ----------
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    projects: Mapped[list["Project"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(one_of("work_type", WORK_TYPES), name="ck_projects_work_type"),
        CheckConstraint(one_of("language", LANGUAGES), name="ck_projects_language"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    work_type: Mapped[str] = mapped_column(String(20), default="other")
    language: Mapped[str] = mapped_column(String(20), default="en")
    deadline_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline_fixed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    budget_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    revisions_included: Mapped[int] = mapped_column(Integer, default=2)
    approver_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    payment_terms: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped["User"] = relationship(back_populates="projects")
    sources: Mapped[list["Source"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Source.id"
    )
    requirements: Mapped[list["Requirement"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Requirement.id"
    )
    flags: Mapped[list["Flag"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Flag.id"
    )
    questions: Mapped[list["Question"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Question.rank"
    )
    versions: Mapped[list["Version"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Version.number"
    )
    client_links: Mapped[list["ClientLink"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="ClientLink.id"
    )
    change_requests: Mapped[list["ChangeRequest"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="ChangeRequest.id"
    )
    revisions: Mapped[list["Revision"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True, order_by="Revision.id"
    )
    llm_calls: Mapped[list["LlmCall"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (CheckConstraint(one_of("kind", SOURCE_KINDS), name="ck_sources_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    raw_text: Mapped[str] = mapped_column(Text, default="")
    redacted_text: Mapped[str] = mapped_column(Text, default="")
    canonical_text: Mapped[str] = mapped_column(Text, default="")
    redaction_map: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="sources")


class Requirement(Base):
    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint(one_of("scope", SCOPES), name="ck_requirements_scope"),
        CheckConstraint(one_of("confirmation", CONFIRMATIONS), name="ck_requirements_confirmation"),
        CheckConstraint(one_of("origin", ORIGINS), name="ck_requirements_origin"),
        CheckConstraint(one_of("priority", PRIORITIES), name="ck_requirements_priority"),
        # The central rule: an AI guess cannot be Included until a human approves it
        CheckConstraint(
            "NOT (scope = 'included' AND origin = 'ai_inferred' AND human_approved = FALSE)",
            name="ck_requirements_ai_needs_approval",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(20), default="undecided")
    confirmation: Mapped[str] = mapped_column(String(20), default="not_confirmed")
    confirmation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin: Mapped[str] = mapped_column(String(20))
    human_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approval_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="requirements")
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan", passive_deletes=True, order_by="Evidence.id"
    )
    dod_items: Mapped[list["DodItem"]] = relationship(
        back_populates="requirement", cascade="all, delete-orphan", passive_deletes=True, order_by="DodItem.id"
    )


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (CheckConstraint(one_of("match_type", MATCH_TYPES), name="ck_evidence_match_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), index=True)
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote: Mapped[str] = mapped_column(Text, default="")
    match_type: Mapped[str] = mapped_column(String(20))

    requirement: Mapped["Requirement"] = relationship(back_populates="evidence")


class Flag(Base):
    __tablename__ = "flags"
    __table_args__ = (
        CheckConstraint(one_of("kind", FLAG_KINDS), name="ck_flags_kind"),
        CheckConstraint(one_of("severity", SEVERITIES), name="ck_flags_severity"),
        CheckConstraint(one_of("status", FLAG_STATUSES), name="ck_flags_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    topic_id: Mapped[str] = mapped_column(String(100))
    term: Mapped[str | None] = mapped_column(String(200), nullable=True)
    start_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    end_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(10), default="medium")
    status: Mapped[str] = mapped_column(String(20), default="open")

    project: Mapped["Project"] = relationship(back_populates="flags")


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint(one_of("status", QUESTION_STATUSES), name="ck_questions_status"),
        CheckConstraint(one_of("answer_kind", ANSWER_KINDS), name="ck_questions_answer_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[str] = mapped_column(String(100))
    topic_label: Mapped[str] = mapped_column(String(200))
    text: Mapped[dict] = mapped_column(JSON)  # {en, hinglish}
    options: Mapped[list] = mapped_column(JSON, default=list)  # list of {en, hinglish}
    why_it_matters: Mapped[dict] = mapped_column(JSON)  # {en, hinglish}
    glossary_terms: Mapped[list] = mapped_column(JSON, default=list)
    rank: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    answer_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="questions")


class DodItem(Base):
    __tablename__ = "dod_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    requirement_id: Mapped[int] = mapped_column(ForeignKey("requirements.id", ondelete="CASCADE"), index=True)
    criterion: Mapped[str] = mapped_column(Text)
    how_to_test: Mapped[str] = mapped_column(Text, default="")
    measurable: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_input: Mapped[bool] = mapped_column(Boolean, default=False)
    suggested_value: Mapped[str | None] = mapped_column(String(200), nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)

    requirement: Mapped["Requirement"] = relationship(back_populates="dod_items")


class Version(Base):
    __tablename__ = "versions"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_versions_project_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="versions")
    confirmations: Mapped[list["ConfirmationRow"]] = relationship(
        back_populates="version", cascade="all, delete-orphan", passive_deletes=True, order_by="ConfirmationRow.id"
    )


@event.listens_for(Version, "before_update")
def block_version_update(mapper, connection, target) -> None:
    """A version is a frozen record. Any attempt to change it is an error."""
    raise RuntimeError("versions are immutable")


class ClientLink(Base):
    __tablename__ = "client_links"
    __table_args__ = (CheckConstraint(one_of("kind", LINK_KINDS), name="ck_client_links_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # only the hash is stored
    version_id: Mapped[int | None] = mapped_column(ForeignKey("versions.id", ondelete="CASCADE"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="client_links")


class ConfirmationRow(Base):
    """The 'confirmations' table. Named ConfirmationRow so it does not clash with the Confirmation type."""

    __tablename__ = "confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("versions.id", ondelete="CASCADE"), index=True)
    link_id: Mapped[int | None] = mapped_column(ForeignKey("client_links.id", ondelete="CASCADE"), nullable=True)
    confirmed_by_name: Mapped[str] = mapped_column(String(100))
    is_approver: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)

    version: Mapped["Version"] = relationship(back_populates="confirmations")


class ChangeRequest(Base):
    __tablename__ = "change_requests"
    __table_args__ = (
        CheckConstraint(one_of("label", CHANGE_LABELS), name="ck_change_requests_label"),
        CheckConstraint(one_of("status", CHANGE_STATUSES), name="ck_change_requests_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    ask_text: Mapped[str] = mapped_column(Text)
    label: Mapped[str] = mapped_column(String(20))
    matched_requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(Text, default="")
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    reply_draft: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="change_requests")


class Revision(Base):
    __tablename__ = "revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    round_number: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    logged_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project"] = relationship(back_populates="revisions")


class LlmCall(Base):
    __tablename__ = "llm_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    prompt_name: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(100))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    cost_estimate: Mapped[float] = mapped_column(default=0.0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped["Project | None"] = relationship(back_populates="llm_calls")