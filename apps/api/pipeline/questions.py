import json
import os

from pipeline.types import QuestionOut
from pipeline.prompt_loader import load_prompt
from pipeline.llm_client import get_llm_client
from pydantic import ValidationError


def generate_questions(requirements, flags, checklist, language, project_id=None) -> list[QuestionOut]:
    """Generate, validate, rank and cap clarification questions. Never raises."""

    try:
        checklist_by_id = {item.id: item for item in checklist}
        topics = []
        requested_ids = set()
        priority = {}

        for flag in flags:
            if flag.kind == "missing":
                item = checklist_by_id.get(flag.topic_id)
                if item is None:
                    continue
                topic_id = flag.topic_id
                label = item.label
                default_question = item.question.en
                default_options = [option.en for option in item.options]
                order = list(checklist_by_id).index(topic_id)
                rank_group = 0 if flag.severity == "high" else 2

            elif flag.kind in ("ambiguous", "reference"):
                if flag.severity not in ("high", "medium"):
                    continue
                term = (flag.term or "").strip()
                reason = (flag.reason or "").strip()
                if not term or not reason:
                    continue
                topic_id = flag.topic_id
                label = f"Meaning of {term}"
                default_question = ""
                default_options = []
                order = 0
                rank_group = 1 if flag.severity == "high" else 2

            else:
                continue

            if topic_id in requested_ids:
                continue

            requested_ids.add(topic_id)
            priority[topic_id] = (rank_group, order)

            topics.append({
                "topic_id": topic_id,
                "kind": flag.kind,
                "label": label,
                "reason": flag.reason,
                "term": flag.term,
                "default_question_en": default_question,
                "default_options_en": default_options,
            })

        if not topics:
            return []

        client_requirements = [
            item.text for item in requirements
            if item.origin == "client_said"
        ]

        input_json = json.dumps({
            "language": language,
            "requirements": client_requirements,
            "topics": topics,
        }, ensure_ascii=False)

        prompt = load_prompt("questions", "v1", input_json=input_json)
        model = os.getenv("MODEL_MAIN", "gemini-3.5-flash-lite")

        response = get_llm_client().complete_json(
            prompt_name="questions",
            prompt_version="v1",
            system=prompt["system"],
            user=prompt["user"],
            model=model,
            max_tokens=4096,
            project_id=project_id,
        )

        if isinstance(response, dict):
            raw_questions = response.get("questions", [])
        else:
            raw_questions = response

        if not isinstance(raw_questions, list):
            raise ValueError("Invalid questions response")

        allowed_glossary = {
            "domain", "hosting", "responsive", "SEO", "API",
            "payment gateway", "dashboard", "wireframe", "prototype",
            "resolution", "revision", "source file", "deadline", "budget",
        }

        valid = []
        topic_map = {topic["topic_id"]: topic for topic in topics}

        for raw in raw_questions:
            if not isinstance(raw, dict):
                continue

            topic_id = raw.get("topic_id")
            if topic_id not in requested_ids:
                continue

            topic = topic_map[topic_id]
            item = checklist_by_id.get(topic_id)

            try:
                text = raw.get("text") or {}
                options = raw.get("options") or []
                why = raw.get("why_it_matters") or {}

                if not isinstance(text, dict) or not isinstance(why, dict):
                    continue

                en = (text.get("en") or "").strip()
                hinglish = (text.get("hinglish") or "").strip()

                if not en:
                    en = topic["default_question_en"]
                if not hinglish and item:
                    hinglish = item.question.hinglish

                if not en or not hinglish:
                    continue

                parsed_options = []
                for option in options:
                    if not isinstance(option, dict):
                        continue
                    option_en = (option.get("en") or "").strip()
                    option_hi = (option.get("hinglish") or "").strip()
                    if option_en and option_hi:
                        parsed_options.append({
                            "en": option_en,
                            "hinglish": option_hi,
                        })

                if len(parsed_options) < 2 and item:
                    parsed_options = [
                        option.model_dump()
                        for option in item.options
                    ]

                if len(parsed_options) < 2:
                    continue

                parsed_options = parsed_options[:5]

                why_en = (why.get("en") or "").strip()
                why_hi = (why.get("hinglish") or "").strip()

                if not why_en:
                    why_en = f"Clarifies: {topic['label']}."
                if not why_hi:
                    why_hi = why_en

                glossary = raw.get("glossary_terms") or []
                glossary = [
                    term for term in glossary
                    if isinstance(term, str) and term in allowed_glossary
                ]

                question = QuestionOut(
                    topic_id=topic_id,
                    topic_label=topic["label"],
                    text={"en": en, "hinglish": hinglish},
                    options=parsed_options,
                    why_it_matters={"en": why_en, "hinglish": why_hi},
                    glossary_terms=glossary,
                    rank=0,
                )
                valid.append(question)

            except (ValidationError, TypeError, ValueError):
                continue

        # Use checklist defaults if the model fails to provide a usable question.
        valid_ids = {question.topic_id for question in valid}
        for topic in topics:
            topic_id = topic["topic_id"]
            item = checklist_by_id.get(topic_id)

            if topic_id in valid_ids or item is None:
                continue

            try:
                fallback = QuestionOut(
                    topic_id=topic_id,
                    topic_label=item.label,
                    text=item.question,
                    options=item.options,
                    why_it_matters={
                        "en": f"Clarifies: {item.label}.",
                        "hinglish": f"{item.label} ko clear karne ke liye.",
                    },
                    glossary_terms=[
                        term for term in item.glossary_terms
                        if term in allowed_glossary
                    ],
                    rank=0,
                )
                if len(fallback.options) >= 2:
                    valid.append(fallback)
            except (ValidationError, TypeError, ValueError):
                continue

        valid.sort(key=lambda question: priority.get(question.topic_id, (9, 0)))

        result = []
        for question in valid[:7]:
            question.rank = len(result) + 1
            result.append(question)

        return result

    except Exception:
        # Complete fallback: checklist defaults for missing topics.
        fallback_questions = []
        try:
            checklist_by_id = {item.id: item for item in checklist}
            missing_flags = [
                flag for flag in flags
                if flag.kind == "missing" and flag.topic_id in checklist_by_id
            ]
            for flag in missing_flags:
                item = checklist_by_id[flag.topic_id]
                if len(item.options) < 2:
                    continue
                fallback_questions.append(QuestionOut(
                    topic_id=item.id,
                    topic_label=item.label,
                    text=item.question,
                    options=item.options,
                    why_it_matters={
                        "en": f"Clarifies: {item.label}.",
                        "hinglish": f"{item.label} ko clear karne ke liye.",
                    },
                    glossary_terms=[],
                    rank=len(fallback_questions) + 1,
                ))
            return fallback_questions[:7]
        except Exception:
            return []
