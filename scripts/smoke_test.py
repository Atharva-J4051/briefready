"""Local API workflow smoke test for NEXORA (BriefReady).

Follows contracts/api_contract.md strictly. Reads connection and login settings
from environment variables (or apps/api/.env if present) and never hardcodes
secrets or personal data.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx


def _load_env_defaults() -> None:
    """Populate missing env vars from apps/api/.env if present."""
    repo_root = Path(__file__).resolve().parents[1]
    env_path = repo_root / "apps" / "api" / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _assert_status(response: httpx.Response, expected: int, step: str) -> None:
    if response.status_code != expected:
        raise RuntimeError(
            f"[{step}] Expected HTTP {expected}, got {response.status_code}: {response.text[:300]}"
        )


def main() -> int:
    _load_env_defaults()
    base_url = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
    email = os.getenv("ADMIN_EMAIL", "")
    password = os.getenv("ADMIN_PASSWORD", "")

    if not email or not password:
        print(
            "ERROR: ADMIN_EMAIL and ADMIN_PASSWORD must be set in environment or apps/api/.env.",
            file=sys.stderr,
        )
        return 1

    synthetic_phone = "9876543210"
    synthetic_email = "sample.client@example.com"
    raw_text = (
        "Need a modern website for my Pune bakery with Home, Menu and Contact pages. "
        f"Customers should be able to send an enquiry. Reach me at {synthetic_phone} or {synthetic_email}."
    )

    project_id: int | None = None

    try:
        with httpx.Client(base_url=base_url, timeout=30.0) as client:
            # 1. Health
            health = client.get("/health")
            _assert_status(health, 200, "1. Health")
            if health.json().get("status") != "ok":
                raise RuntimeError(f"[1. Health] Unexpected payload: {health.json()}")
            print("PASS [1/7] GET /health -> ok")

            # 2. Login
            login = client.post(
                "/auth/login",
                json={"email": email, "password": password},
            )
            _assert_status(login, 200, "2. Login")
            token = login.json().get("access_token")
            if not token:
                raise RuntimeError("[2. Login] Missing access_token in response.")
            headers = {"Authorization": f"Bearer {token}"}
            print("PASS [2/7] POST /auth/login -> token acquired")

            # 3. Create project
            proj = client.post(
                "/projects",
                headers=headers,
                json={
                    "name": "Smoke test bakery website",
                    "work_type": "website",
                    "language": "en",
                    "revisions_included": 2,
                },
            )
            _assert_status(proj, 201, "3. Create project")
            project_id = proj.json()["id"]
            print(f"PASS [3/7] POST /projects -> id={project_id}")

            # 4. Add text source
            src = client.post(
                f"/projects/{project_id}/sources/text",
                headers=headers,
                json={"raw_text": raw_text, "extra_hide": ["Pune bakery"]},
            )
            _assert_status(src, 201, "4. Add text source")
            src_data = src.json()
            if "raw_text" in src_data:
                raise RuntimeError("[4. Add text source] API response leaked raw_text.")
            canonical = src_data.get("canonical_text", "")
            if synthetic_phone in canonical or synthetic_email in canonical:
                raise RuntimeError(
                    "[4. Add text source] Personal identifiers were not redacted."
                )
            source_id = src_data["id"]
            print(f"PASS [4/7] POST /projects/{project_id}/sources/text -> id={source_id}")

            # 5. Analyse
            analyse = client.post(
                f"/projects/{project_id}/analyse",
                headers=headers,
                json={"source_id": source_id},
            )
            _assert_status(analyse, 200, "5. Analyse")
            print(f"PASS [5/7] POST /projects/{project_id}/analyse -> 200")

            # 6. Read project detail
            detail_resp = client.get(f"/projects/{project_id}", headers=headers)
            _assert_status(detail_resp, 200, "6. Read project detail")
            detail = detail_resp.json()
            requirements = detail.get("requirements", [])
            print(
                f"PASS [6/7] GET /projects/{project_id} -> {len(requirements)} requirements"
            )

            # 7. Verify unapproved AI-inferred requirement cannot be marked Included
            ai_reqs = [
                r
                for r in requirements
                if r.get("origin") == "ai_inferred" and not r.get("human_approved")
            ]
            if not ai_reqs:
                raise RuntimeError(
                    "[7. Approval guard] No unapproved ai_inferred requirement was returned "
                    "to verify the 409 ai_inferred_not_approved rule."
                )

            target_rid = ai_reqs[0]["id"]
            blocked = client.patch(
                f"/projects/{project_id}/requirements/{target_rid}",
                headers=headers,
                json={"scope": "included"},
            )
            _assert_status(blocked, 409, "7. Block unapproved ai_inferred")
            err_code = blocked.json().get("detail", {}).get("code")
            if err_code != "ai_inferred_not_approved":
                raise RuntimeError(
                    f"[7. Approval guard] Expected code ai_inferred_not_approved, got {err_code}"
                )
            print("PASS [7/7] Unapproved ai_inferred requirement blocked with 409")

    except httpx.ConnectError as exc:
        print(
            f"ERROR: Could not connect to local API at {base_url}: {exc}",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(f"SMOKE TEST FAILED: {exc}", file=sys.stderr)
        return 1
    finally:
        if project_id is not None:
            try:
                with httpx.Client(base_url=base_url, timeout=10.0) as cleanup_client:
                    login_resp = cleanup_client.post(
                        "/auth/login",
                        json={"email": email, "password": password},
                    )
                    if login_resp.status_code == 200:
                        tok = login_resp.json().get("access_token")
                        cleanup_client.delete(
                            f"/projects/{project_id}",
                            headers={"Authorization": f"Bearer {tok}"},
                        )
            except Exception:
                pass

    print("SMOKE TEST PASSED (7/7 checks).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
