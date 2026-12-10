
import os
import json
import time
import hashlib
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from google.genai import types

load_dotenv()

_here = Path(__file__).resolve()
ROOT_DIR = _here.parents[1] if (_here.parents[1] / "contracts").exists() else _here.parents[3]
CACHE_DIR = Path(tempfile.gettempdir()) / ".llm_cache" if os.getenv("VERCEL") else ROOT_DIR / ".llm_cache"
FIXTURE_DIR = ROOT_DIR / "contracts" / "fixtures" / "llm"


class LLMClient:

    def __init__(self):
        self.client = None

        if os.getenv("LLM_MOCK") != "1":
            self.client = genai.Client(
                api_key=os.getenv("GEMINI_API_KEY")
            )

    def _cache_path(self, model, system, user):
        content = model + system + user
        key = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return CACHE_DIR / f"{key}.txt"

    def _mock_response(self, prompt_name, extension):
        path = FIXTURE_DIR / f"{prompt_name}.{extension}"

        if not path.exists():
            raise FileNotFoundError(
                f"Mock fixture not found: {path}"
            )

        return path.read_text(encoding="utf-8")

    def _is_retryable(self, exc):
        if isinstance(exc, errors.APIError):
            status = getattr(exc, "code", None)
            if status is None:
                status = getattr(exc, "status_code", None)

            return status == 429 or (
                isinstance(status, int) and status >= 500
            )

        # Connection and timeout errors from the HTTP transport
        return type(exc).__name__ in (
            "ConnectError",
            "ConnectTimeout",
            "ReadTimeout",
            "WriteTimeout",
            "TimeoutException",
            "NetworkError",
        )

    def _generate(self, prompt_name, prompt_version,
                  system, user, model, max_tokens, project_id):

        for attempt in range(2):
            start = time.perf_counter()

            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=user,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        max_output_tokens=max_tokens,
                    ),
                )

                latency_ms = int(
                    (time.perf_counter() - start) * 1000
                )

                # Extract token usage from Gemini
                usage = response.usage_metadata
                tokens_in = getattr(
                    usage, "prompt_token_count", 0
                ) or 0
                tokens_out = getattr(
                    usage, "candidates_token_count", 0
                ) or 0

                # Log every successful real API call
                try:
                    from services.llm_log import log_llm_call

                    log_llm_call(
                        prompt_name=prompt_name,
                        prompt_version=prompt_version,
                        model=model,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        latency_ms=latency_ms,
                        cost_estimate=0.0,
                        project_id=project_id,
                    )
                except Exception:
                    pass

                # Join text from all response parts
                parts = []
                for candidate in response.candidates or []:
                    if candidate.content and candidate.content.parts:
                        for part in candidate.content.parts:
                            if part.text:
                                parts.append(part.text)

                return "\n".join(parts) if parts else (response.text or "")

            except Exception as exc:
                if attempt == 0 and self._is_retryable(exc):
                    time.sleep(2)
                    continue
                raise

    def _get_text(self, prompt_name, prompt_version,
                  system, user, model, max_tokens, project_id):

        cache_path = self._cache_path(model, system, user)

        if cache_path.exists():
            return cache_path.read_text(encoding="utf-8")

        reply = self._generate(
            prompt_name, prompt_version,
            system, user, model, max_tokens, project_id
        )

        return reply

    def complete_json(
        self, prompt_name, prompt_version, system, user,
        model, max_tokens=4096, project_id=None
    ) -> dict:

        if os.getenv("LLM_MOCK") == "1":
            raw = self._mock_response(prompt_name, "json")
            return json.loads(raw)

        cache_path = self._cache_path(model, system, user)

        if cache_path.exists():
            return self._parse_json(
                cache_path.read_text(encoding="utf-8")
            )

        current_user = user

        for attempt in range(2):
            reply = self._get_text(
                prompt_name, prompt_version,
                system, current_user,
                model, max_tokens, project_id
            )

            try:
                result = self._parse_json(reply)

                try:
                    CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    cache_path.write_text(reply, encoding="utf-8")
                except OSError:
                    pass

                return result

            except (ValueError, json.JSONDecodeError) as exc:
                if attempt == 0:
                    current_user = (
                        user
                        + "\n\nYour previous reply was not valid JSON "
                        + f"(error: {exc}). "
                        + "Reply again with ONE valid JSON object only."
                    )

        raise ValueError("LLM did not return valid JSON")

    def _parse_json(self, reply):
        text = reply.strip()

        # Remove Markdown code fences
        if text.startswith("```"):
            lines = text.splitlines()

            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]

            lines = lines[1:]
            text = "\n".join(lines).strip()

        # Extract the JSON object
        start = text.find("{")
        end = text.rfind("}")

        if start == -1 or end == -1 or end < start:
            raise ValueError("No JSON object found")

        return json.loads(text[start:end + 1])

    def complete_text(
        self, prompt_name, prompt_version, system, user,
        model, max_tokens=500, project_id=None
    ) -> str:

        if os.getenv("LLM_MOCK") == "1":
            return self._mock_response(prompt_name, "txt")

        cache_path = self._cache_path(model, system, user)

        if cache_path.exists():
            return cache_path.read_text(encoding="utf-8")

        reply = self._get_text(
            prompt_name, prompt_version,
            system, user, model, max_tokens, project_id
        )

        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(reply, encoding="utf-8")
        except OSError:
            pass

        return reply


_llm_client = None


def get_llm_client() -> LLMClient:
    global _llm_client

    if _llm_client is None:
        _llm_client = LLMClient()

    return _llm_client
