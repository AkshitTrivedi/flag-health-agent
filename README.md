# <img src="frontend/app/icon.svg" alt="Flag Health Agent" width="32" align="absmiddle" /> Flag Health Agent (Toggle Wars — Track 02)

> **The model explains. Code decides. A human acts.**

[![CI](https://github.com/AkshitTrivedi/flag-health-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AkshitTrivedi/flag-health-agent/actions/workflows/ci.yml) [![Live Demo](https://img.shields.io/badge/Live%20Demo-flag--health--agent.vercel.app-10b981?style=flat&logo=vercel)](https://flag-health-agent.vercel.app) [![Pitch Deck](https://img.shields.io/badge/Pitch%20Deck-%2Fpresentation-6366f1?style=flat)](https://flag-health-agent.vercel.app/presentation)

[**Open Live App**](https://flag-health-agent.vercel.app) · [**Open Pitch Deck (`/presentation`)**](https://flag-health-agent.vercel.app/presentation) · [**Demo Video (Loom/YouTube)**](https://flag-health-agent.vercel.app/presentation) · [**GitHub Actions CI**](https://github.com/AkshitTrivedi/flag-health-agent/actions)

An AI agent for [Flagsmith Experimentation](https://docs.flagsmith.com/experimentation) that audits feature flags and A/B experiments across their full lifecycle — **Pre-launch checks (`C1–C8`)**, **Post-launch Bayesian results (`R1–R5` & SRM)**, and **Stale/dead flag cleanup** — with grounded explanations and strict human-in-the-loop `[Approve]` gates.

*Built for Toggle Wars (WeMakeDevs × Flagsmith), Track 02: AI Agents and Feature Flags.*

---

## Judge Map (Where Every Track 02 Criterion Lives)

| Criterion | What to Check in 60 Seconds | Exact Code Location |
|---|---|---|
| **Use of Flagsmith** | Reads Flagsmith experiments, resolves `MetricDefinitionV1.definition.event` (`/experiment-metrics/{id}/`), reads results/exposures, lists project features, and proposes Flagsmith patches — without Flagsmith config/fixtures the agent has nothing to audit | [`backend/flagsmith_client.py`](backend/flagsmith_client.py), [`demo_app/broken_checkout/`](demo_app/broken_checkout) |
| **Clear Lifecycle Output** | Deterministic `BLOCKER` / `WARNING` / `OK` cards citing Flagsmith docs & exact `file:line` evidence + Bayesian stats (`Lift`, `95% CI`, `Win Probability`, `SRM p-value`) | [`backend/checks/prelaunch.py`](backend/checks/prelaunch.py), [`backend/checks/results.py`](backend/checks/results.py), [`backend/checks/stale.py`](backend/checks/stale.py) |
| **Human Approval Gate** | `[Approve]` modal (also inline inside the floating **Ask Agent** chat) shows exact unified `diff_preview`; Dry-Run Safety ON by default (`APPROVE_DRY_RUN=true`); server explicitly forbids `start_experiment` / `launch` calls (`PermissionError` / HTTP 403); persistent `Action & Approval Audit Log` in **IST** with live GitHub PR links | [`backend/agent/approvals.py`](backend/agent/approvals.py), [`frontend/components/ApprovalDialog.tsx`](frontend/components/ApprovalDialog.tsx), [`frontend/components/ChatPanel.tsx`](frontend/components/ChatPanel.tsx) |
| **Trust & Verification** | Every LLM summary passes `verify_explanation()` checking `file:line` refs, `%` numbers, and auto-launch claims against deterministic evidence — falls back cleanly to a verified template on mismatch or model outage | [`backend/agent/verifier.py`](backend/agent/verifier.py), [`backend/agent/explainer.py`](backend/agent/explainer.py) |
| **Zero-Setup Judge Replay** | Works immediately with **zero external API keys** across 6 deterministic demo scenes covering broken JS/TS setup, Python identity drift, clean setup, inconclusive Bayesian results, chi-square SRM failure, and stale flags | [`demo_app/fixtures/scenes.json`](demo_app/fixtures/scenes.json), [`backend/api_routes.py`](backend/api_routes.py) |
| **Interactive Pitch Deck** | Plain-English 7-slide HTML presentation at [`/presentation`](https://flag-health-agent.vercel.app/presentation) with keyboard navigation and direct **Open Live Demo** handoff | [`frontend/components/PresentationDeck.tsx`](frontend/components/PresentationDeck.tsx), [`frontend/app/presentation/page.tsx`](frontend/app/presentation/page.tsx) |
| **Automated CI & E2E** | GitHub Actions workflow runs Python `pytest` (`100` specs) + `ruff`, Vitest (`13` specs) + `eslint` + `next build`, plus local Playwright Chromium E2E checks (`2` specs) | [`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`frontend/e2e/workflows.spec.ts`](frontend/e2e/workflows.spec.ts) |

---

## Architecture: One Agent, Three Lifecycle Tools

1. **Tool 1 — Pre-launch Checker (`C1–C8`)** (`backend/checks/prelaunch.py` + `backend/scanner/code_scanner.py`):
   - `C1`: Metric `definition.event` matches `trackEvent` / `track_event` string in code (case-sensitive typo detector)
   - `C2`: Variation uses `useExperiment` / `getExperimentFlag` / `get_experiment_flag` / `trackExposureEvent` instead of plain `getValue` (which skips `$flag_exposure`)
   - `C3`: Exposure identity matches conversion identity
   - `C4`: Hypothesis specifies change, target metric, magnitude, and timeframe
   - `C5`: All multivariate options have non-empty keys
   - `C6`: Reserved for custom multi-arm rollout allocation checks
   - `C7`: `sum` / `mean` metrics send numeric values in `trackEvent`
   - `C8`: SDK initialized with `enableEvents: true` / `enable_events=True`
2. **Tool 2 — Post-launch Results Reader (`R1–R5`)** (`backend/checks/results.py`):
   - Ported from Flagsmith's `api/experimentation/stats.py` delta-method & chi-squared math:
   - `R1`: Minimum sample floor (`>= 50` identities/arm, `>= 5` occurrence conversions)
   - `R2`: Bayesian win-probability threshold (`5%–95%` inconclusive guard -> `DO_NOT_SHIP`, `<= 5%` -> `ROLLBACK`, `>= 95%` -> `SHIP`)
   - `R3`: `95%` credible interval crossing `0%`
   - `R4`: Pearson chi-squared Sample Ratio Mismatch (`p < 0.001` -> `INVALID_SRM` blocker)
   - `R5`: Peeking advisory when running `< 7` days
3. **Tool 3 — Stale & Dead Flag Finder** (`backend/checks/stale.py`):
   - Cross-references Flagsmith flag state/age/stage with Python AST + comment-safe JS/TS code references (`STALE_100_PCT`, `DEAD_UNREFERENCED`, `HEALTHY`, while protecting `ACTIVE_EXPERIMENT` flags from archival).

---

## Multi-Provider LLM Benchmark (`backend/scripts/benchmark_llms.py`)

Measured locally on 3 strict function-calling routing prompts (`prelaunch_checker`, `results_reader`, `stale_flag_finder`):

| Provider | Model | Accuracy | Avg Latency | Status |
|---|---|---|---|---|
| `nvidia` | `nvidia/nemotron-3.5-lightning-30b-a3b` | `3/3` | `761 ms` | PASS |
| `groq` | `qwen/qwen3.8-27b` | `3/3` | `1164 ms` | PASS |
| `openrouter` | `nvidia/nemotron-3.5-lightning:free` | `3/3` | `1407 ms` | PASS |
| `gemini` | `gemini-3.1-flash-lite` | `3/3` | `1604 ms` | PASS |

All providers fail over cleanly in priority order with per-provider timeout enforcement (`asyncio.wait_for`), falling back to deterministic rule routing if keys are absent or quotas fail.

---

## Time-Saved Benchmark (`backend/scripts/benchmark_time_saved.py`)

Measured across 10 deterministic rule runs + 1 live LLM-verified end-to-end pass per scene (`6/6` scenes passed verification with `groq/qwen/qwen3.8-27b`):

| Scene | Deterministic Rules (Median) | Live End-to-End (LLM + Verifier) | Est. Manual Audit | Verifier |
|---|---|---|---|---|
| `broken-signup` | `6.73 ms` | `2,701 ms` | `~10 min` | `verified=True` |
| `identity-drift` | `4.32 ms` | `1,052 ms` | `~10 min` | `verified=True` |
| `clean-ready` | `5.54 ms` | `1,302 ms` | `~8 min` | `verified=True` |
| `results-inconclusive` | `0.25 ms` | `1,084 ms` | `~8 min` | `verified=True` |
| `results-srm` | `0.19 ms` | `1,115 ms` | `~8 min` | `verified=True` |
| `stale-flags` | `33.56 ms` | `944 ms` | `~12 min` | `verified=True` |
| **Total (All 6 Audits)** | **`50.59 ms`** | **`8.20 s`** | **`~56 min`** | **6/6 PASS** |

---

## Quick Local Setup (5 Commands, Works With or Without API Keys)

**Prerequisites:** Python `3.13` + `uv`, Node.js `>= 20`.

```powershell
# 1. Backend environment (Python 3.13)
cd backend; uv sync --python 3.13

# 2. Optional: create backend/.env with FLAGSMITH_API_TOKEN / LLM keys
#    (Skip if trying Fixture Replay mode — works with zero keys out of the box)

# 3. Start FastAPI backend on :8000
.venv\Scripts\python.exe -m uvicorn main:app --port 8000

# 4. In a second terminal, install & run Next.js 16 frontend on :3000
cd frontend; npm install; npm run dev
```

### Run Verification Suites
```powershell
# Backend tests (100 pytest specs) & ruff linter
cd backend; .venv\Scripts\python.exe -m pytest -v; .venv\Scripts\python.exe -m ruff check .

# Frontend Vitest suite (13 specs), ESLint, Production build, and Playwright E2E (2 specs)
cd frontend; npm test; npm run lint; npm run build; npm run test:e2e
```

---

## Honest Limitations

Full engineering boundaries are documented in [`LIMITATIONS.md`](LIMITATIONS.md):

1. **Static Code Scanning Bounds:** `backend/scanner/code_scanner.py` uses Python's `ast` module and comment-stripped JS/TS regexes; dynamic computed event names (e.g., `trackEvent(eventVar)`) cannot be statically matched without runtime instrumentation.
2. **Ephemeral Serverless Filesystems:** Live disk patching (`dry_run=false`) works on local checkouts inside `workspace_root`; hosted deployments (e.g., Vercel serverless functions) force `APPROVE_DRY_RUN=true` so demo viewers can safely preview diffs and audit logs without mutating deployed read-only artifacts.
3. **Flagsmith Free vs Warehouse Plans:** Full Managed Experimentation API reads (`FLAGSMITH_API_TOKEN` + `FLAGSMITH_ENVIRONMENT_KEY`) require an enabled Flagsmith environment; when unconfigured or offline, `/svc/api/*` automatically serves the verified Flagsmith-shaped replay fixtures from [`demo_app/fixtures/scenes.json`](demo_app/fixtures/scenes.json).
