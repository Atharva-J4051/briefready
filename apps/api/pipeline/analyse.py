from pipeline.evidence import locate_quote
from pipeline.types import AnalysisOutput, DeadlineOut, FlagOut, I18n, QuestionOut, RequirementOut


def run_analysis(canonical_text: str, work_type_hint: str | None, today_iso: str, project_id: int | None = None) -> AnalysisOutput:
    """STUB (Atharva replaces): first two lines become requirements; one fixed flag and question."""
    # Take the first two non-empty lines of the client text
    lines = [ln.strip() for ln in canonical_text.split(chr(10)) if ln.strip()][:2]
    requirements = []
    for line in lines:
        # Check that the line really exists in the client text
        match = locate_quote(canonical_text, line)
        found = match.match_type != 'unverified'
        requirements.append(RequirementOut(
            text=line[:200],
            quote=line,
            origin='client_said' if found else 'ai_inferred',
            start_offset=match.start_offset,
            end_offset=match.end_offset,
            match_type=match.match_type,
            checklist_ids=[],
        ))

    # One fixed "missing information" flag
    flags = [FlagOut(kind='missing', topic_id='pages', reason='The number of pages is not stated.', severity='high')]

    # One fixed question for the client, in English and Hinglish
    questions = [QuestionOut(
        topic_id='pages',
        topic_label='Number of pages',
        text=I18n(en='How many pages do you need?', hinglish='Aapko kitne pages chahiye?'),
        options=[
            I18n(en='1 to 3 pages', hinglish='1 se 3 pages'),
            I18n(en='4 to 6 pages', hinglish='4 se 6 pages'),
            I18n(en='7 to 10 pages', hinglish='7 se 10 pages'),
        ],
        why_it_matters=I18n(en='It decides the price and the time.', hinglish='Isse price aur time decide hota hai.'),
        glossary_terms=[],
        rank=1,
    )]

    # Use the hint only if it is one of the allowed work types
    hint_ok = work_type_hint in ('website', 'app', 'design', 'video', 'writing', 'social', 'data_entry')
    return AnalysisOutput(
        work_type=work_type_hint if hint_ok else 'website',
        client_language='en',
        requirements=requirements,
        flags=flags,
        deadline=DeadlineOut(),
        budget_mention=None,
        questions=questions,
    )