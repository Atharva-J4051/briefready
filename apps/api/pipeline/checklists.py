from pathlib import Path

import yaml

from pipeline.types import ChecklistItem


_here = Path(__file__).resolve()
ROOT_DIR = _here.parents[1] if (_here.parents[1] / "data").exists() else _here.parents[3]
CHECKLIST_DIR = ROOT_DIR / "data" / "checklists"

FILE_MAP = {
    "website": "web.yaml",
    "app": "web.yaml",
    "design": "design.yaml",
    "video": "video.yaml",
}

CHECKLIST_CACHE: dict[str, list[ChecklistItem]] = {}


def load_checklist(work_type: str) -> list[ChecklistItem]:
    """Load and validate checklist items for a work type."""

    filename = FILE_MAP.get(work_type, "general.yaml")

    if filename in CHECKLIST_CACHE:
        return CHECKLIST_CACHE[filename]

    path = CHECKLIST_DIR / filename

    if not path.exists() and filename != "general.yaml":
        path = CHECKLIST_DIR / "general.yaml"
        filename = "general.yaml"

    if not path.exists():
        CHECKLIST_CACHE[filename] = []
        return []

    try:
        with path.open("r", encoding="utf-8") as file:
            data = yaml.safe_load(file) or []

        if not isinstance(data, list):
            return []

        items = [ChecklistItem(**item) for item in data]
        CHECKLIST_CACHE[filename] = items
        return items

    except (OSError, yaml.YAMLError, TypeError, ValueError):
        return []
