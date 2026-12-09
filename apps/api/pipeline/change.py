import json
import os

from pipeline.types import ApprovedItem, ChangeAskOut
from pipeline.prompt_loader import load_prompt, safe_client_text
from pipeline.llm_client import get_llm_client
from pipeline.evidence import locate_quote


VALID_LABELS = {
    "in_scope", "new", "contradicts", "clarification"
}


REPLIES = {
    "en": {
        "in_scope": (
            "Thanks! This is already part of the approved brief ({item}). "
            "I will take care of it as part of the current work."
        ),
        "new": (
            "Thanks for the idea! This is outside the approved brief. "
            "I can add it as a change request. Shall I share what it adds "
            "in time and cost?"
        ),
        "contradicts": (
            "This changes what we agreed in the approved brief ({item}). "
            "Do you want to update it? If yes, I will record it as a change request."
        ),
        "clarification": "Sure, happy to clarify. [add your answer here]",
        "needs_review": (
            "Let me check this against our approved brief and get back to you."
        ),
    },
    "hinglish": {
        "in_scope": (
            "Thanks! Yeh approved brief ({item}) mein already included hai. "
            "Main ise current work ke part ke roop mein complete kar dunga."
        ),
        "new": (
            "Idea ke liye thanks! Yeh approved brief mein included nahi hai. "
            "Main ise change request ke roop mein add kar sakta hoon. "
            "Kya main aapko iska extra time aur cost bata doon?"
        ),
        "contradicts": (
            "Yeh approved brief ({item}) mein hui agreement ko change karta hai. "
            "Kya aap ise update karna chahte hain? Agar haan, toh main ise "
            "change request ke roop mein record kar dunga."
        ),
        "clarification": (
            "Bilkul, main clarify kar deta hoon. [yahan apna answer add karein]"
        ),
        "needs_review": (
            "Main ise approved brief ke saath check karke aapko bata dunga."
        ),
    },
}


def _fallback(message_text: str) -> list[ChangeAskOut]:
    return [
        ChangeAskOut(
            ask_text=message_text[:300],
            label="needs_review",
            matched_requirement_id=None,
            reason="The AI could not check this message. Please read it yourself.",
            quote=None,
            reply_draft=REPLIES["en"]["needs_review"],
        )
    ]


def _polish_reply(
    label: str,
    ask_text: str,
    matched_item_text: str | None,
    language: str,
    draft: str,
    project_id: int | None,
) -> str:
    if os.getenv("LLM_MOCK") == "1":
        return draft

    try:
        input_json = json.dumps(
            {
                "label": label,
                "ask_text": ask_text,
                "matched_item_text": matched_item_text,
                "language": language,
                "draft": draft,
            },
            ensure_ascii=False,
        )

        system, user = load_prompt(
            "reply", "v1", input_json=input_json
        )

        polished = get_llm_client().complete_text(
            prompt_name="reply",
            prompt_version="v1",
            system=system,
            user=user,
            model=os.getenv("MODEL_FAST", "gemini-3.5-flash-lite"),
            max_tokens=200,
            project_id=project_id,
        )

        polished = polished.strip()

        if polished and len(polished) <= 400:
            return polished

    except Exception:
        pass

    return draft


def check_change(
    message_text: str,
    approved_items: list[ApprovedItem],
    recent_context: str,
    language: str,
    project_id: int | None = None,
) -> list[ChangeAskOut]:
    """Classify later client asks against the approved brief. Never raises."""

    try:
        input_json = json.dumps(
            {
                "language": language,
                "approved_items": [
                    {
                        "id": item.id,
                        "text": item.text,
                        "dod": item.dod,
                    }
                    for item in approved_items
                ],
                "recent_context": recent_context,
                "message": safe_client_text(message_text),
            },
            ensure_ascii=False,
        )

        system, user = load_prompt(
            "change", "v1", input_json=input_json
        )

        response = get_llm_client().complete_json(
            prompt_name="change",
            prompt_version="v1",
            system=system,
            user=user,
            model=os.getenv("MODEL_MAIN", "gemini-3.5-flash-lite"),
            max_tokens=2000,
            project_id=project_id,
        )

        raw_asks = response.get("asks") if isinstance(response, dict) else None

        if not isinstance(raw_asks, list) or not raw_asks:
            return _fallback(message_text)

        approved_by_id = {item.id: item for item in approved_items}
        results = []

        for raw in raw_asks:
            if not isinstance(raw, dict):
                continue

            ask_text = raw.get("ask_text")
            if not isinstance(ask_text, str) or not ask_text.strip():
                continue
            ask_text = ask_text.strip()

            label = raw.get("label")
            if label not in VALID_LABELS:
                label = "needs_review"

            matched_id = raw.get("matched_requirement_id")
            if matched_id not in approved_by_id:
                matched_id = None

            if label in {"in_scope", "contradicts"} and matched_id is None:
                label = "needs_review"

            quote = raw.get("quote")
            match = locate_quote(message_text, quote) if isinstance(quote, str) else None

            if (
                match is None
                or match.match_type not in {"exact", "approximate"}
                or match.start_offset is None
                or match.end_offset is None
            ):
                quote = None
                label = "needs_review"
            else:
                quote = message_text[match.start_offset:match.end_offset]

            matched_item = approved_by_id.get(matched_id)
            matched_text = matched_item.text if matched_item else None

            reply_language = "hinglish" if language == "hinglish" else "en"
            draft = REPLIES[reply_language][label].format(
                item=matched_text or ""
            )

            draft = _polish_reply(
                label=label,
                ask_text=ask_text,
                matched_item_text=matched_text,
                language=language,
                draft=draft,
                project_id=project_id,
            )

            reason = raw.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                reason = "The request was checked against the approved brief."

            results.append(
                ChangeAskOut(
                    ask_text=ask_text[:300],
                    label=label,
                    matched_requirement_id=matched_id,
                    reason=reason,
                    quote=quote,
                    reply_draft=draft,
                )
            )

        return results if results else _fallback(message_text)

    except Exception:
        return _fallback(message_text)
