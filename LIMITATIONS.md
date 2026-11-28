# Known Limitations & Honest Engineering Boundaries

Flag Health Agent intentionally separates **deterministic verification** from **LLM explanation** and refuses autonomous experiment launches. Below are the exact scope boundaries and engineering limitations as of submission.

## 1. Static Code Scanner Boundaries (`backend/scanner/code_scanner.py` & `backend/checks/stale.py`)
- **Static literals only:** Python calls are extracted via the standard-library `ast` module and JS/TS calls via comment-stripped regular expressions. Dynamically constructed event or feature names (for example, `flagsmith.trackEvent(eventVar)` or template interpolations spanning variables) cannot be statically matched without runtime tracing.
- **Supported SDK families:** Currently scans Python (`flagsmith` SDK methods `Flagsmith`, `get_identity_flags`, `get_experiment_flag`, `track_exposure_event`, `track_event`, `get_feature_value`, `is_feature_enabled`) and JS/TS/React (`flagsmith.init`, `identify`, `useExperiment`, `getExperimentFlag`, `trackExposureEvent`, `trackEvent`, `getValue`, `hasFeature`). Other language SDKs (Go, Ruby, Java, Swift) are out of scope in v0.1.
- **No git blame history lookup yet:** Stale age checks rely on Flagsmith flag timestamps (`created_date` / `age_days` / lifecycle stage) and current code references rather than scanning git commit history.

## 2. Live Flagsmith Cloud Dependencies (`backend/flagsmith_client.py`)
- **Experimentation feature availability:** Live reads (`GET /environments/{env_key}/experiments/`, `experiment-metrics/{id}/`, `experiments/{id}/results/`) require a Flagsmith account/environment with Experimentation enabled and valid `FLAGSMITH_API_TOKEN` + `FLAGSMITH_ENVIRONMENT_KEY`.
- **Zero-key resilience:** When Flagsmith credentials are omitted or unreachable, `/svc/api/*` transparently falls back to verified Flagsmith-shaped replay fixtures ([`demo_app/fixtures/scenes.json`](demo_app/fixtures/scenes.json)) and clearly labels `source_mode: "fixture"` / `"Fixture Replay"` in the UI—never silently pretending live data came from cloud.

## 3. Approval & Deployment Safety (`backend/agent/approvals.py`)
- **Dry-run enforced in serverless cloud:** Local checkouts support `APPROVE_DRY_RUN=false` (`Live Patch Mode`) with strict `workspace_root` path-traversal checks. Hosted serverless deployments (such as Vercel where `VERCEL` env is set) force `dry_run=true` so visitors can safely inspect `diff_preview` payloads and audit logs without mutating shared read-only function bundles.
- **In-memory audit store on serverless:** Approval history during a session is tracked in memory per server instance (plus deterministic fixture action re-hydration on cold lambda starts so `[Approve]` never 404s); long-term multi-user audit persistence would require a database backing store (e.g., Postgres).
- **Human must still start experiments:** By design (`FlagsmithClient.assert_action_allowed` + `/svc/api/agent/chat` safety guard), the agent **cannot** call `/start`, `/launch`, or `/complete` automatically.

## 4. Verification Guard Scope (`backend/agent/verifier.py`)
- The verifier validates `file:line` references, numeric percentages, and forbidden auto-launch promises in LLM prose against deterministic tool outputs. Subtle qualitative phrasing nuances outside file paths, numbers, and launch claims still rely on prompt instructions and human inspection.
