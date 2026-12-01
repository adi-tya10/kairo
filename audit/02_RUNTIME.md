# Phase 2: Runtime & Toolchain Verification (`02_RUNTIME.md`)

> **Safety Note:** Workspace root `.env` has `APP_ENV=production` pointing to live Supabase, Neo4j AuraDB, Upstash Redis, Groq, and Brevo SMTP. To avoid touching production data, all backend test/eval commands were executed with OS-level test environment overrides (`APP_ENV=test`, mock URLs/keys, `CELERY_TASK_ALWAYS_EAGER=true`). Live `uvicorn`, `celery`, and `next dev` servers were **not** started against `.env`, and no local Docker DBs were spun up.

## 1. Command Execution Log

| Component | Command | Exit Code | Result / Evidence |
| :--- | :--- | :---: | :--- |
| **Backend Lint** | `.\.venv\Scripts\ruff.exe check --config pyproject.toml apps/api packages workers scripts` | `0` | `All checks passed!` |
| **Backend Types** | `.\.venv\Scripts\mypy.exe --config-file pyproject.toml apps packages workers` | `0` | `Success: no issues found in 92 source files` |
| **Backend Tests (.venv)** | `.\.venv\Scripts\pytest.exe apps/api/tests -v --cov=apps/api/app --cov=workers --cov-report=term-missing --cov-fail-under=85` | `2` | **Collection error (19 files):** `ModuleNotFoundError: No module named 'supabase'` in `.venv` (Python 3.13.13). |
| **Backend Tests (Global Python, Full)** | `python -m pytest apps/api/tests -v ...` (`C:\Python314\python.exe`) | `N/A` (Hung >120s) | Hung at `test_slack_webhook.py::test_slack_webhook_valid_event_accepted_and_deduplicated` because `celery_app.send_task` retries connecting to offline `redis://localhost:6379/0`. |
| **Backend Tests (Global Python, Filtered)** | `python -m pytest apps/api/tests --ignore=apps/api/tests/test_slack_webhook.py --cov=apps/api/app --cov=workers --cov-report=term-missing --cov-fail-under=85` | `1` | **173 passed, 8 skipped** (`test_graph_real_db.py`, `test_team_real_db.py`), **18 tests in `test_slack_webhook.py` excluded due to hang**. Coverage = **75.62%** (failed `--cov-fail-under=85`). |
| **Benchmark Eval** | `python scripts/run_benchmark_eval.py` (with `APP_ENV=test`) | `0` | `ALL 12 GOALS (G-01..G-12) BENCHMARK VERIFIED & PASSED (100%)` (in-memory unit evaluation). |
| **Python Vuln Scan** | `.\.venv\Scripts\pip-audit.exe -r apps/api/requirements.txt` | `N/A` (Hung >60s) | Timed out / hung waiting for vulnerability DB. Marked **UNVERIFIED**. |
| **Web Install** | `cd apps/web; pnpm install --frozen-lockfile` | `1` | Installed packages, exited 1 due to `ERR_PNPM_IGNORED_BUILDS` (`unrs-resolver@1.12.2`). |
| **Web Typecheck** | `cd apps/web; .\node_modules\.bin\tsc.cmd --noEmit` | `0` | Zero TypeScript errors. |
| **Web Lint** | `cd apps/web; pnpm lint` (`next lint`) | `1` | Fails non-interactively because no `.eslintrc.json` exists (`? How would you like to configure ESLint?`). |
| **Web Build** | `cd apps/web; pnpm build` (`next build`) | `0` | Compiled & generated 9 static pages (`/`, `/_not-found`, `/auth`, `/dashboard`, `/download`, `/onboarding`, `/register`). |
| **Web Vuln Audit** | `cd apps/web; pnpm audit --audit-level=high` | `1` | **57 vulnerabilities** (`4 low | 24 moderate | 24 high | 5 critical`), including `next 14.2.3` Critical Auth Bypass (`GHSA-f82v-jwr5-mffw`) & Windows RCE. |
| **Desktop Install** | `cd apps/desktop; pnpm install --frozen-lockfile` | `0` | Installed cleanly. |
| **Desktop Typecheck** | `cd apps/desktop; .\node_modules\.bin\tsc.cmd --noEmit` | `0` | Zero TypeScript errors. |
| **Desktop Build** | `cd apps/desktop; pnpm build` (`tsc && vite build`) | `0` | Built `dist/`, with Vite chunk-size warning (`dist/assets/index-Chg85IEU.js 518.81 kB > 500 kB`). |
| **Desktop Vuln Audit** | `cd apps/desktop; pnpm audit --audit-level=high` | `1` | **11 vulnerabilities** (`1 low | 8 moderate | 2 high`: `vite`, `source-map-js`). |
| **Desktop Rust Check** | `cd apps/desktop/src-tauri; cargo check` | `0` | Compiled `kairo-desktop v0.1.0` in 57.68s with 0 errors. |
| **Live Stack / E2E** | `uvicorn`, `celery`, `next dev`, `playwright` | `Not Run` | Not started safely due to production `.env` and lack of local DB/Redis containers. Dependent live E2E items marked **UNVERIFIED**. |
