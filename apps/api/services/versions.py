import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from errors import DomainError
from models import Project, Version
from schemas import FinaliseResult, GateWarning, LinkWithToken, Snapshot, VersionSummary
from services.brief import build_markdown
from services.links import create_link
from services.rules import has_trusted_evidence

CONFIRM_LINK_DAYS = 14


def failure(code: str, message: str, target_type: str, target_id: int | None = None) -> dict:
    """One gate failure in the shape of the contract."""
    return {"code": code, "message": message, "target_type": target_type, "target_id": target_id}


def short(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def payment_terms_are_empty(terms: dict | None) -> bool:
    if not terms:
        return True
    return (
        terms.get("advance_percent") is None
        and not terms.get("milestones")
        and terms.get("acceptance_window_days") is None
        and terms.get("payment_due_days") is None
        and terms.get("udyam_registered") is None
    )


def check_gate(db: Session, project: Project) -> tuple[list[dict], list[dict]]:
    """Rule R5. Returns (failures, warnings). Failures block finalising. Warnings never do."""
    requirements = list(project.requirements)
    included = [r for r in requirements if r.scope == "included"]
    failures: list[dict] = []
    warnings: list[dict] = []

    if not included:
        failures.append(failure("nothing_included", "Include at least one requirement in the scope.", "project"))

    for flag in project.flags:
        if flag.kind == "missing" and flag.severity == "high" and flag.status == "open":
            failures.append(
                failure(
                    "critical_missing_open",
                    "Important information is still missing: " + flag.reason,
                    "flag",
                    flag.id,
                )
            )

    for requirement in included:
        not_approved_guess = requirement.origin == "ai_inferred" and not requirement.human_approved
        said_without_proof = requirement.origin == "client_said" and not has_trusted_evidence(requirement)
        if not_approved_guess or said_without_proof:
            failures.append(
                failure(
                    "included_not_trusted",
                    '"' + short(requirement.text) + "\" is not backed by the client's own words. "
                    "Approve it with a note, or take it out of the scope.",
                    "requirement",
                    requirement.id,
                )
            )

    for requirement in included:
        if not requirement.dod_items:
            failures.append(
                failure(
                    "included_without_dod",
                    '"' + short(requirement.text) + '" has no "done" checks yet. Add at least one.',
                    "requirement",
                    requirement.id,
                )
            )

    for requirement in included:
        for item in requirement.dod_items:
            if not item.confirmed:
                failures.append(
                    failure(
                        "dod_unconfirmed",
                        'The "done" check "' + short(item.criterion) + '" is not confirmed yet.',
                        "dod",
                        item.id,
                    )
                )

    if project.deadline_date is None or project.deadline_reason is None or project.deadline_fixed is None:
        failures.append(
            failure(
                "deadline_incomplete",
                "Set the deadline date, the reason for it, and whether it is fixed or flexible.",
                "project",
            )
        )

    if not (project.approver_name or "").strip():
        failures.append(failure("approver_missing", "Write the name of the person who approves the brief.", "project"))

    # ---- Warnings (never block) ----
    terms = project.payment_terms
    if payment_terms_are_empty(terms):
        warnings.append(
            {"code": "payment_terms_empty", "message": "No payment terms are written down. Consider adding them."}
        )
    if terms and terms.get("udyam_registered") == "yes" and (terms.get("payment_due_days") or 0) > 45:
        warnings.append(
            {
                "code": "udyam_due_days_over_45",
                "message": "The client is Udyam registered and the payment due days are above 45. "
                "Please check the MSME payment rules with a professional.",
            }
        )
    if any(item.confirmed and not item.measurable for r in included for item in r.dod_items):
        warnings.append(
            {
                "code": "dod_not_measurable",
                "message": 'Some confirmed "done" checks cannot be measured. Numbers or yes/no checks work best.',
            }
        )
    return failures, warnings


def build_snapshot(db: Session, project: Project) -> dict:
    """The frozen copy of the brief, in the Snapshot shape of the contract."""
    included, excluded, undecided = [], [], []
    for requirement in project.requirements:
        if requirement.scope == "included":
            quote = None
            for evidence in requirement.evidence:
                if evidence.match_type in ("exact", "approximate"):
                    quote = evidence.quote
                    break
            included.append(
                {
                    "requirement_id": requirement.id,
                    "text": requirement.text,
                    "origin": requirement.origin,
                    "quote": quote,
                    "dod": [
                        {"criterion": item.criterion, "how_to_test": item.how_to_test}
                        for item in requirement.dod_items
                    ],
                }
            )
        elif requirement.scope == "excluded":
            excluded.append({"requirement_id": requirement.id, "text": requirement.text})
        else:
            undecided.append({"requirement_id": requirement.id, "text": requirement.text})

    return {
        "schema_version": 1,
        "project": {
            "name": project.name,
            "work_type": project.work_type,
            "language": project.language,
            "deadline": {
                "date_iso": project.deadline_date.isoformat() if project.deadline_date else None,
                "reason": project.deadline_reason,
                "fixed": project.deadline_fixed,
            },
            "budget_paise": project.budget_paise,
            "revisions_included": project.revisions_included,
            "approver_name": (project.approver_name or "").strip(),
            "payment_terms": deepcopy(project.payment_terms) if project.payment_terms else None,
        },
        "included": included,
        "excluded": excluded,
        "undecided": undecided,
        "frozen_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def compute_sha256(snapshot: dict) -> str:
    """Rule R6: SHA-256 of the snapshot as sorted, compact JSON, written as lowercase hex."""
    text = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_latest_version(db: Session, project_id: int) -> Version | None:
    return db.scalar(
        select(Version).where(Version.project_id == project_id).order_by(Version.number.desc()).limit(1)
    )


def finalise(db: Session, project: Project) -> FinaliseResult:
    """Run the gate, then freeze a new version and make a confirm link for it. One transaction."""
    failures, warnings = check_gate(db, project)
    if failures:
        raise DomainError(
            422,
            "gate_failed",
            "The brief is not ready to finalise. Please fix the listed problems.",
            extra={"failures": failures},
        )

    highest = db.scalar(select(func.max(Version.number)).where(Version.project_id == project.id)) or 0
    number = highest + 1
    snapshot = build_snapshot(db, project)
    sha256 = compute_sha256(snapshot)

    try:
        version = Version(project_id=project.id, number=number, snapshot=snapshot, sha256=sha256)
        db.add(version)
        db.flush()
        link, token = create_link(db, project.id, "confirm", version.id, CONFIRM_LINK_DAYS)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(version)
    db.refresh(link)

    return FinaliseResult(
        version=VersionSummary.model_validate(version),
        snapshot=Snapshot.model_validate(snapshot),
        brief_markdown=build_markdown(snapshot, number, sha256),
        warnings=[GateWarning(**warning) for warning in warnings],
        confirm_link=LinkWithToken(
            id=link.id,
            kind="confirm",
            token=token,  # shown only in this response
            url_path="/c/" + token,
            expires_at=link.expires_at,
        ),
    )