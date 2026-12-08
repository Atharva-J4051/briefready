from pipeline.types import ApprovedItem, ChangeAskOut


def check_change(message_text: str, approved_items: list[ApprovedItem], recent_context: str, language: str, project_id: int | None = None) -> list[ChangeAskOut]:
    """STUB (Atharva replaces): the whole message is labelled needs_review."""
    # Label the whole client message as "needs_review" for now
    return [ChangeAskOut(
        ask_text=message_text[:300],
        label='needs_review',
        matched_requirement_id=None,
        reason='Stub: not analysed yet.',
        quote=None,
        reply_draft='Let me check this against our approved brief and get back to you.',
    )]