
from pathlib import Path
import re

_here = Path(__file__).resolve()
ROOT_DIR = _here.parents[1] if (_here.parents[1] / "prompts").exists() else _here.parents[3]


def load_prompt(name: str, version: str, **values) -> tuple[str, str]:
    prompt_path = ROOT_DIR / "prompts" / f"{name}_{version}.txt"

    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")

    lines = prompt_path.read_text(encoding="utf-8").splitlines()

    system_marker = "=== SYSTEM ==="
    user_marker = "=== USER ==="

    if lines.count(system_marker) != 1 or lines.count(user_marker) != 1:
        raise ValueError("Prompt must contain exactly one SYSTEM and USER section")

    system_index = lines.index(system_marker)
    user_index = lines.index(user_marker)

    if system_index >= user_index:
        raise ValueError("SYSTEM section must appear before USER section")

    system = "\n".join(lines[system_index + 1:user_index]).strip()
    user = "\n".join(lines[user_index + 1:]).strip()

    for key, value in values.items():
        placeholder = "{{" + key + "}}"
        system = system.replace(placeholder, str(value))
        user = user.replace(placeholder, str(value))

    if re.search(r"\{\{.*?\}\}", system + "\n" + user):
        raise ValueError("Unreplaced placeholder found in prompt")

    return system, user


def safe_client_text(text: str) -> str:
    return text.replace("</client_text>", "< /client_text>")
