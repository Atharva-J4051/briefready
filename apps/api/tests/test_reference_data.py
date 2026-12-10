import json
from pathlib import Path

import pytest
import yaml

from pipeline.types import ChecklistItem


REPO_ROOT = Path(__file__).resolve().parents[3]
CHECKLISTS_DIR = REPO_ROOT / "data" / "checklists"
GLOSSARY_PATH = REPO_ROOT / "data" / "glossary" / "terms.json"
TEMPLATES_PATH = REPO_ROOT / "data" / "dod_templates" / "templates.yaml"

ALLOWED_GLOSSARY_KEYS = {
    "responsive",
    "hosting",
    "domain",
    "cms",
    "seo",
    "wireframe",
    "api",
    "backup",
    "ssl",
    "landing_page",
    "plugin",
    "revision",
    "source_file",
    "deliverable",
    "mockup",
}

WORK_TYPE_TO_CHECKLIST = {
    "website": "web.yaml",
    "app": "web.yaml",
    "design": "design.yaml",
    "video": "video.yaml",
    "writing": "general.yaml",
    "social": "general.yaml",
    "data_entry": "general.yaml",
    "other": "general.yaml",
}


def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_only_expected_checklist_files_exist():
    yaml_files = sorted(p.name for p in CHECKLISTS_DIR.glob("*.yaml"))
    assert yaml_files == ["design.yaml", "general.yaml", "video.yaml", "web.yaml"]


@pytest.mark.parametrize(
    "work_type,expected_file",
    list(WORK_TYPE_TO_CHECKLIST.items()),
)
def test_work_type_mapping_resolves_to_existing_valid_checklist(
    work_type: str, expected_file: str
):
    path = CHECKLISTS_DIR / expected_file
    assert path.exists(), f"Missing checklist {expected_file} for {work_type}"
    data = _load_yaml(path)
    assert isinstance(data.get("work_type"), str)
    assert data.get("reviewed_by") is None
    assert isinstance(data.get("items"), list) and len(data["items"]) >= 5


def test_checklist_schemas_unique_ids_deadline_and_options():
    for path in sorted(CHECKLISTS_DIR.glob("*.yaml")):
        data = _load_yaml(path)
        assert "work_type" in data
        assert "reviewed_by" in data
        assert data["reviewed_by"] is None
        items = data["items"]
        seen_ids: set[str] = set()

        for raw_item in items:
            item = ChecklistItem(**raw_item)
            assert item.id == item.id.lower()
            assert " " not in item.id
            assert item.id not in seen_ids, f"Duplicate id {item.id} in {path.name}"
            seen_ids.add(item.id)

            assert item.question.en.strip()
            assert item.question.hinglish.strip()
            assert 3 <= len(item.options) <= 5
            for opt in item.options:
                assert opt.en.strip()
                assert opt.hinglish.strip()

        assert "deadline" in seen_ids, f"Missing deadline item in {path.name}"


def test_glossary_schema_and_checklist_filtering():
    with GLOSSARY_PATH.open("r", encoding="utf-8") as f:
        glossary = json.load(f)

    assert isinstance(glossary, dict)
    assert set(glossary.keys()).issubset(ALLOWED_GLOSSARY_KEYS)
    assert set(glossary.keys()) == ALLOWED_GLOSSARY_KEYS

    for key, entry in glossary.items():
        assert key == key.lower()
        assert "en" in entry and "hinglish" in entry
        for lang in ("en", "hinglish"):
            assert set(entry[lang].keys()) == {"term", "meaning", "example"}
            assert entry[lang]["term"].strip()
            assert entry[lang]["meaning"].strip()
            assert entry[lang]["example"].strip()
        # Verify Hinglish stays in Roman script (ASCII printable punctuation/letters).
        for field in ("term", "meaning", "example"):
            assert entry["hinglish"][field].isascii()

    for path in sorted(CHECKLISTS_DIR.glob("*.yaml")):
        data = _load_yaml(path)
        for raw_item in data["items"]:
            item = ChecklistItem(**raw_item)
            combined_text = (
                item.question.en
                + " "
                + item.question.hinglish
                + " "
                + " ".join(o.en + " " + o.hinglish for o in item.options)
            ).casefold()
            for term_key in item.glossary_terms:
                assert term_key in ALLOWED_GLOSSARY_KEYS
                assert term_key in glossary
                # Only include glossary_terms when the technical word actually appears.
                readable = term_key.replace("_", " ")
                assert (
                    readable in combined_text or term_key in combined_text
                ), f"{term_key} listed in {path.name}:{item.id} but not present in text"


def test_dod_templates_structure_and_measurability():
    data = _load_yaml(TEMPLATES_PATH)
    assert isinstance(data, dict)
    templates = data.get("templates")
    assert isinstance(templates, list) and len(templates) >= 5

    seen_ids: set[str] = set()
    for tpl in templates:
        tpl_id = tpl["id"]
        assert isinstance(tpl_id, str) and tpl_id
        assert tpl_id not in seen_ids
        seen_ids.add(tpl_id)

        keywords = tpl["match_keywords"]
        assert isinstance(keywords, list) and len(keywords) >= 2
        assert all(isinstance(k, str) and k == k.lower() and k.strip() for k in keywords)

        criteria = tpl["criteria"]
        assert isinstance(criteria, list) and len(criteria) >= 2
        for entry in criteria:
            criterion = entry["criterion"]
            how_to_test = entry["how_to_test"]
            assert isinstance(criterion, str) and criterion.strip()
            assert isinstance(how_to_test, str) and how_to_test.strip()
            combined = f"{criterion} {how_to_test}"
            has_measure = any(ch.isdigit() for ch in combined) or "yes/no" in combined.casefold()
            assert has_measure, f"Criterion lacks measurable check: {criterion}"
            if "suggested" in criterion.casefold():
                assert "requires client input" in criterion.casefold()


def test_golden_requests_labels_and_changes_schema():
    golden_dir = REPO_ROOT / "eval" / "golden"
    requests_dir = golden_dir / "requests"
    labels_path = golden_dir / "labels.json"
    changes_path = golden_dir / "changes.json"

    with labels_path.open("r", encoding="utf-8") as f:
        labels = json.load(f)
    with changes_path.open("r", encoding="utf-8") as f:
        changes = json.load(f)

    request_files = sorted(p.stem for p in requests_dir.glob("*.txt"))
    assert len(request_files) == 10
    assert set(request_files) == set(labels.keys())

    for req_id, entry in labels.items():
        text = (requests_dir / f"{req_id}.txt").read_text(encoding="utf-8").strip()
        assert text
        assert entry["work_type"] in WORK_TYPE_TO_CHECKLIST
        assert entry["source"] in ("real", "synthetic")
        assert entry["language"] in ("en", "hinglish")
        assert isinstance(entry["expected_requirements"], list)
        assert len(entry["expected_requirements"]) >= 1

        checklist_file = CHECKLISTS_DIR / WORK_TYPE_TO_CHECKLIST[entry["work_type"]]
        checklist_ids = {item["id"] for item in _load_yaml(checklist_file)["items"]}
        for topic_id in entry["expected_missing"]:
            assert topic_id in checklist_ids, (
                f"{req_id}: {topic_id} not in {checklist_file.name}"
            )

    assert isinstance(changes, list) and len(changes) == 15
    valid_labels = {"in_scope", "new", "contradicts", "clarification", "needs_review"}
    seen_labels: set[str] = set()
    for ch in changes:
        assert ch["id"]
        assert ch["message"].strip()
        assert ch["expected_label"] in valid_labels
        seen_labels.add(ch["expected_label"])
        item_ids = {item["id"] for item in ch["approved_items"]}
        assert all(isinstance(i, int) for i in item_ids)
        if ch["expected_matched_id"] is not None:
            assert ch["expected_matched_id"] in item_ids
    assert seen_labels == valid_labels
