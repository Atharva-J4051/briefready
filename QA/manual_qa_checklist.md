# Manual QA Checklist — NEXORA (Playbook Section 12.2)

- **Date**: 2026-12-08
- **Tester**: Akshara (with QA engineering review)
- **Branch / Base Commit**: `akshara/whatsapp-parser` (`84b5b38` + uncommitted local work)
- **Test Data Type**: Synthetic only (no real client data)

## Status Summary

- Automated module & data unit tests (Q1 parser, Q2 redaction, Q3 reference data, Q4 golden schema): **PASS** (executed via `pytest` in `apps/api`)
- End-to-end API, LLM pipeline, and Frontend UI checks: **NOT RUN** (backend API `apps/api/main.py` / `routers/` / `services/` / `models.py`, AI pipeline `apps/api/pipeline/*.py`, and frontend UI flows are not yet implemented or running in this repository)

## Section 12.2 Checklist

| # | Area / Check | Expected Pass Condition | Status | Notes / Reproduction |
|---|---|---|---|---|
| 1 | Build and startup | API starts; `GET /health` returns `{status:'ok'}`; frontend builds; no missing env vars silently ignored | NOT RUN | `apps/api/main.py`, `apps/api/config.py`, `apps/api/db.py`, `apps/api/requirements.txt` do not exist yet (Aryan A0/A1). |
| 2 | Authentication and ownership | Valid login works; invalid login fails; no token returns 401; user A cannot read/edit/delete user B's project | NOT RUN | `apps/api/auth.py`, `routers/auth.py`, `routers/projects.py` do not exist yet (Aryan A1). |
| 3 | Text and WhatsApp input (module level) | `.txt` import maps speakers; BOM & CRLF/LF handled; wrapped lines & emoji preserved; wrong sender raises `ValueError`; `.zip` rejected | PASS | Verified by `python -m pytest tests/test_whatsapp_parser.py -q` (19/19 passed, synthetic data). |
| 4 | Text and WhatsApp input (API routes & limits) | Text source saves canonical text; preview stores nothing; `>50,000` chars and `>2 MB` return `413`; wrong sender returns `400` | NOT RUN | `apps/api/routers/sources.py` and `services/sources.py` do not exist yet (Aryan A2). |
| 5 | Redaction (module level) | Phone, email, UPI, PAN-like, Aadhaar-like, and literal case-insensitive `extra_hide` replaced with stable tokens; false-positive controls pass | PASS | Verified by `python -m pytest tests/test_redaction.py -q` (10/10 passed, synthetic data). |
| 6 | Redaction preview & logging | Redacted preview visible before LLM; no originals appear in API responses or logs | NOT RUN | `routers/sources.py` and `frontend` preview flow not runnable end-to-end yet (Aryan A2, Krishna K3). |
| 7 | Evidence | Exact/approximate quotes point to canonical source; unverified quotes have null offsets and stay `ai_inferred`; emoji does not shift highlights | NOT RUN | `apps/api/pipeline/evidence.py` and `pipeline/analyse.py` do not exist yet (Atharva T2/T3). |
| 8 | Missing information & reference data | Checklists, glossary, and DoD templates parse; deadline item in every checklist; unique IDs; work-type mapping & glossary keys valid | PASS | Verified by `python -m pytest tests/test_reference_data.py -q` (13/13 passed, synthetic data). |
| 9 | Missing information (pipeline) | Critical checklist gaps create flags; AI-inferred requirements do not satisfy coverage; <=7 questions published | NOT RUN | `apps/api/pipeline/checklists.py`, `analyse.py`, `questions.py` do not exist yet (Atharva T3/T4). |
| 10 | Human approval | `included` + `ai_inferred` + `human_approved=false` rejected (`409`); approval requires note (`422`); `origin` cannot be edited | NOT RUN | `apps/api/services/rules.py` and `routers/requirements.py` do not exist yet (Aryan A3). |
| 11 | Client questions (no-login link) | No-login `/c/{token}` loads; option/custom/`not_sure` work; `not_sure` does not resolve flags; expired/revoked links return `410` | NOT RUN | `apps/api/routers/client.py`, `services/links.py`, `services/answers.py` do not exist yet (Aryan A4, Krishna K5). |
| 12 | Definition of Done | Included items get DoD; `measurable` computed by code; DoD must be confirmed before finalise | NOT RUN | `apps/api/pipeline/dod.py` and `routers/dod.py` do not exist yet (Atharva T5, Aryan A5). |
| 13 | Finalise and confirmation | Gate blocks missing critical flags, untrusted Included items, missing DoD, incomplete deadline, missing approver; creates immutable version + SHA-256 | NOT RUN | `apps/api/services/versions.py` and `routers/versions.py` do not exist yet (Aryan A5). |
| 14 | Confirmation states & approver | Non-approver waits for approver; approver marks version approved; exact disclaimer visible | NOT RUN | `apps/api/routers/client_confirm.py` does not exist yet (Aryan A5, Krishna K7). |
| 15 | Change detection | No approved version returns `409 no_confirmed_version`; labels & matched IDs validated; uncertain quote becomes `needs_review`; reply stays draft only | NOT RUN | `apps/api/pipeline/change.py` and `routers/changes.py` do not exist yet (Atharva T6, Aryan A6). |
| 16 | Revision limit | Revision count increments; limit returns `409 revision_limit_reached` directing user to create change request | NOT RUN | `apps/api/routers/changes.py` revisions endpoints do not exist yet (Aryan A6). |
| 17 | Deletion and privacy | `DELETE /projects/{id}` removes child rows; client page exposes only contract fields; no secret or raw PII committed | NOT RUN | API deletion route not implemented yet (Aryan A1/A7). Repo scan confirms no secrets or real PII committed. |
| 18 | Evaluation and demo | Golden dataset files parse and match schema; real/synthetic separated; smoke test runs cleanly against local API | NOT RUN (Eval/Smoke) / PASS (Golden schema) | Golden schema validated (10 synthetic requests, 15 synthetic changes; teammate spot-check: NOT DONE). `scripts/smoke_test.py` could not pass end-to-end because local API is unavailable (`ConnectionError`). |
