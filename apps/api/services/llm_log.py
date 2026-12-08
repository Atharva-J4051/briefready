def log_llm_call(prompt_name: str, prompt_version: str, model: str, tokens_in: int, tokens_out: int,
                 latency_ms: int, cost_estimate: float, project_id: int | None) -> None:
    """STUB (Aryan replaces in task A3): prints one line."""
    # For now, just print one line for every AI call
    print('llm_call', prompt_name, prompt_version, model, tokens_in, tokens_out, latency_ms, cost_estimate, project_id)


def count_llm_calls(project_id: int) -> int:
    """STUB (Aryan replaces in task A3)."""
    # Fake count: always says 0 calls so far
    return 0