from sqlalchemy import func, select

from db import SessionLocal
from models import LlmCall


def log_llm_call(
    prompt_name: str,
    prompt_version: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    latency_ms: int,
    cost_estimate: float,
    project_id: int | None,
) -> None:
    """Save one row about an AI call. Uses its own session and never raises an error."""
    try:
        with SessionLocal() as db:
            db.add(
                LlmCall(
                    project_id=project_id,
                    prompt_name=prompt_name,
                    prompt_version=prompt_version,
                    model=model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    latency_ms=latency_ms,
                    cost_estimate=cost_estimate,
                )
            )
            db.commit()
    except Exception as error:
        # Logging must never break the real request
        print("log_llm_call failed:", error)


def count_llm_calls(project_id: int) -> int:
    """How many AI calls this project has used so far."""
    with SessionLocal() as db:
        count = db.scalar(select(func.count()).select_from(LlmCall).where(LlmCall.project_id == project_id))
        return count or 0