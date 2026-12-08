from pipeline.types import DodCriterionOut


def generate_dod(requirement_text: str, work_type: str, project_id: int | None = None) -> list[DodCriterionOut]:
    """STUB (Atharva replaces)."""
    # Return one simple "definition of done" criterion for the requirement
    return [DodCriterionOut(
        criterion='The client confirms the delivered result matches: ' + requirement_text,
        how_to_test='Show the result to the client and get a yes or no.',
        measurable=True,
        needs_input=False,
        suggested_value=None,
    )]


def lint_measurable(criterion: str, how_to_test: str) -> bool:
    """STUB (Atharva replaces): true when the text contains a digit."""
    # Fake check: treat the text as measurable if it has any number in it
    return any(ch.isdigit() for ch in criterion + ' ' + how_to_test)