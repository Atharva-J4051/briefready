# BriefReady evaluation

Small-sample results from the team's own test set; real and synthetic examples are counted separately.

## Run

From `apps/api` with the venv active:

    python ../../eval/run_eval.py              # real LLM calls (needs GEMINI_API_KEY in .env)
    python ../../eval/run_eval.py --limit 2    # only the first 2 requests
    python ../../eval/run_eval.py --mock       # LLM_MOCK=1, fixtures only

Note: `--limit` limits requests only. All change examples always run.
Mock numbers are NOT accuracy numbers: they only test that the script runs.

Each run writes `eval/results/results_<YYYYMMDD_HHMM>.md` and a `.json` file next to it.

## Data

- `eval/golden/requests/R01.txt` to `R10.txt`: 10 client requests
- `eval/golden/labels.json`: expected missing items and requirements per request
- `eval/golden/changes.json`: 15 later client messages with expected labels

All 10 requests are synthetic. There are 0 real examples. Do not present these results as general accuracy.

## Metrics

1. Evidence validity: share of requirements with an exact or approximate quote match, share of ai_inferred requirements, number of unverified quotes.
2. Gap finding: micro precision, recall and F1 of missing-item flags against expected_missing.
3. Change detection: accuracy of the first label, confusion table, matched-ID share.
4. DoD quality: share of generated criteria that pass the measurable check.

## Latest real run (Gemini, 10 synthetic requests, 0 pipeline errors)

| Metric | n | Result |
|---|---:|---|
| Evidence exact/approximate share | 40 | 1.000 (0 unverified quotes) |
| Gap finding precision / recall / F1 | 10 | 0.778 / 0.269 / 0.400 |
| Change first-label accuracy | 15 | 0.667 |
| Change matched-ID share | 15 | 0.800 |
| DoD measurable share | 20 | 1.000 |

Known weakness: gap-finding recall is low. The model misses many expected missing items.
The DoD measurable share is checked by a simple code rule, so it is not a quality guarantee.
Full report: `eval/results/results_20261208_2227.md`.
