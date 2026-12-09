from errors import DomainError
from models import Requirement


def validate_requirement_state(requirement: Requirement) -> None:
    """Rule R1. Check the FINAL state of a requirement, after an edit has been applied.

    Raises a DomainError when the state is not allowed.
    """
    # (a) Approving needs a written note
    if requirement.human_approved and not (requirement.approval_note or "").strip():
        raise DomainError(422, "approval_note_required", "Please write a short note on why you approve this.")

    # (b) An AI guess cannot be Included unless a human approved it
    # (this also fires when an approval is withdrawn while the item is still Included)
    if requirement.scope == "included" and requirement.origin == "ai_inferred" and not requirement.human_approved:
        raise DomainError(
            409,
            "ai_inferred_not_approved",
            "This requirement was guessed by the AI. Approve it with a note before including it.",
        )

    # (c) Confirming needs a written note
    if requirement.confirmation == "confirmed" and not (requirement.confirmation_note or "").strip():
        raise DomainError(422, "confirmation_note_required", "Please write a short note on how this was confirmed.")


def has_trusted_evidence(requirement: Requirement) -> bool:
    """True when the client's own words were found: any evidence row that is exact or approximate."""
    return any(item.match_type in ("exact", "approximate") for item in requirement.evidence)