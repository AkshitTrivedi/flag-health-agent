# Demo App & Judge Replay Fixtures

This directory contains realistic Flagsmith SDK sample codebases (TypeScript/React and Python) plus zero-key offline replay fixtures (`fixtures/scenes.json`) for all Toggle Wars Track 02 scenarios.

## Directory Layout

- `broken_checkout/` — **Scene 1 (`broken-signup`, Priya's Story)**: React + TypeScript checkout with deliberate pre-launch mistakes:
  - `src/signupHandler.ts`: calls `flagsmith.trackEvent("signup_complete", { value: 1 })` instead of `"signup_completed"` (**C1 BLOCKER**)
  - `src/SignupButton.tsx`: calls `flagsmith.getValue("signup_cta_copy")` instead of `useExperiment("signup_cta_copy")` (**C2 BLOCKER**)
  - `experiment_config.json`: vague hypothesis `"improve signups"` (**C4 WARNING**)
  - `src/initFlagsmith.ts`: initializes with `enableEvents: false` (**C8 BLOCKER**)
- `py_service/` — **Scene 2 (`identity-drift`)**: Python Flagsmith service with:
  - `checkout_worker.py`: exposes with `anon_session_id` (`get_experiment_flag`) and converts with `account.user_id` (`track_event`) (**C3 BLOCKER**)
  - `experiment_config.json`: multivariate option `"one_page_express"` has `"key": null` (**C5 BLOCKER**)
  - `checkout_worker.py`: also reads `legacy_promo_banner` and `enable_ai_search` for Tool 3 cross-reference scanning
- `clean_app/` — **Scene 3 (`clean-ready`)**: Valid React + TypeScript setup where all checks **C1–C8** pass (`ready_to_launch: true`, `auto_started: false`).
- `fixtures/scenes.json` — All replay scenes keyed by ID plus `"scenes"` metadata list:
  - `broken-signup` (Tool 1 pre-launch)
  - `identity-drift` (Tool 1 pre-launch)
  - `clean-ready` (Tool 1 pre-launch)
  - `results-inconclusive` (Tool 2 results: day 4, +11.2% lift, CI `[-0.031, +0.148]`, 78.4% chance to win)
  - `results-srm` (Tool 2 results: day 6, 820 vs 380 split, chi-squared SRM `p < 0.001`)
  - `stale-flags` (Tool 3 stale flag audit: `legacy_promo_banner`, `unused_dark_beta`, `signup_cta_copy`, `enable_ai_search`)

## Verification

Run the fixture & pre-launch test suite from `backend/`:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_demo_app_fixtures.py -v
```
