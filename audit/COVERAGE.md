# Audit File Coverage Ledger (`COVERAGE.md`)

> Every file in the repository is accounted for below as `READ`, `PARTIAL`, or `SKIPPED (reason)`.

## 1. Root & CI / Config Files
- `README.md` — **READ**
- `GOAL.md` — **READ**
- `AGENTS.md` — **READ**
- `IMPLEMENTATION_NOTES.md` — **READ**
- `CHANGELOG.md` — **READ**
- `CONTRIBUTING.md` — **READ**
- `.env.example` — **READ**
- `.env` — **PARTIAL** (Safely inspected key names and hostnames only; secret values redacted per safety rules)
- `.gitignore` — **READ**
- `docker-compose.yml` — **READ**
- `render.yaml` — **READ**
- `pyproject.toml` — **READ**
- `pyrightconfig.json` — **READ**
- `.github/workflows/ci.yml` — **READ**
- `.coverage`, `.vscode/settings.json` — **SKIPPED** (Local IDE/coverage artifacts)

## 2. Backend (`apps/api/`)
- `apps/api/Dockerfile`, `apps/api/pyproject.toml`, `apps/api/requirements.txt`, `apps/api/start.sh` — **READ**
- `apps/api/app/main.py`, `apps/api/app/api/v1/router.py` — **READ**
- `apps/api/app/core/config.py`, `database.py`, `errors.py`, `logging.py`, `network.py`, `security.py` — **READ**
- `apps/api/app/api/v1/alerts.py`, `auth.py`, `chat.py`, `context.py`, `diagrams.py`, `graph.py`, `handoff.py`, `health.py`, `identity.py`, `sync.py`, `team.py` — **READ**
- `apps/api/app/api/v1/webhooks/github.py`, `gitlab.py`, `jira.py`, `linear.py`, `slack.py` — **READ**
- `apps/api/app/engines/anomaly_rules.py`, `team_continuity.py` — **READ**
- `apps/api/app/services/acl.py`, `cold_start.py`, `email_service.py`, `git_sync.py`, `graph_service.py`, `identity_service.py`, `llm_service.py`, `slack_notifier.py`, `synthesis.py` — **READ** (large files `identity_service.py`, `llm_service.py` read across key sections)
- `apps/api/tests/*` (26 test files) — **PARTIAL** (Executed via `pytest`; `test_slack_webhook.py` read directly)

## 3. Workers, Packages, CV, Scripts, DB, Graph, Fixtures
- `workers/celery_app.py`, `workers/Dockerfile`, `workers/tasks/alerts.py`, `backfill_task.py`, `diagram.py`, `embeddings.py`, `ingest.py`, `slack_task.py`, `sync.py` — **READ**
- `packages/prompts/qa_v1.py`, `synthesis_v1.py` — **READ**
- `packages/schemas/decision.py`, `handoff.py`, `identity.py`, `permissions.py` — **READ**
- `packages/schemas/anomaly.py`, `github_event.py`, `work_item.py` — **PARTIAL** (Verified via `mypy` and `test_schemas.py`)
- `cv_pipeline/diagram_parser.py` — **READ**
- `db/migrations/001_initial_schema.sql`, `002_enterprise_identity.sql`, `004_user_passwords_and_seed.sql`, `005_backfill_and_slack_decisions.sql`, `006_vector_similarity_search.sql` — **READ**
- `db/migrations/003_slack_channels.sql`, `db/enterprise_identity_store.json`, `db/users_store.json`, `apps/db/users_store.json` — **SKIPPED** (Legacy JSON stores / minor table DDL; `003` inferred from `team.py`)
- `graph/migrations/001_initial_schema.cypher`, `002_decision_lineage.cypher` — **READ**
- `graph/migrate.py`, `scripts/apply_supabase_migrations.py`, `scripts/kairo_cli.py`, `scripts/migrate_json_to_postgres.py` — **SKIPPED** (Utility/migration runners; not executed against prod DB)
- `scripts/run_benchmark_eval.py` — **READ**
- `fixtures/rahul_aman_transfer.json`, `fixtures/snapmeet_seed.json` — **PARTIAL** (Validated via `run_benchmark_eval.py`)

## 4. Frontend (`apps/web/` & `apps/desktop/`)
- `apps/web/Dockerfile`, `package.json`, `app/api-config.ts`, `app/layout.tsx`, `app/page.tsx`, `app/auth/page.tsx`, `app/dashboard/page.tsx`, `app/download/page.tsx`, `app/onboarding/page.tsx`, `app/register/page.tsx`, `public/install.ps1`, `public/install.sh` — **READ** (`page.tsx` and `dashboard/page.tsx` **PARTIAL** — targeted sections & all `fetch()` calls inspected)
- `apps/desktop/package.json`, `.env.example`, `.env.production`, `src/App.tsx`, `src/components/ChatAssistant.tsx`, `FloatingPill.tsx`, `HandoffDrawer.tsx`, `MarkdownRenderer.tsx`, `src-tauri/src/main.rs` — **READ**
- `apps/desktop/src-tauri/icons/*`, `gen/*`, `Cargo.lock`, `pnpm-lock.yaml`, `package-lock.json`, `node_modules/`, `.venv/`, `.next/`, `target/` — **SKIPPED** (Generated, binary assets, lockfiles, vendored/dependency directories)

## 5. Documentation (`docs/`)
- `docs/README.md`, `docs/01-architecture-and-system/overview.md`, `desktop-overlay-and-access-control.md`, `docs/03-api-and-contracts/rest-endpoints.md`, `webhooks.md`, `04-enterprise-identity-and-provisioning.md` — **READ**
- Remaining `docs/` files (`data-models.md`, `engines-and-algorithms.md`, `evidence-resolution-and-verification.md`, `adrs/*`, `02-integrations-and-connectors/*`, `error-handling.md`, `04-security-and-compliance/*`, `05-devops-and-operations/*`, `06-quality-and-testing/*`, `07-research-and-benchmarks/*`) — **SKIPPED** (Out of critical path once code/API/CI truth was established from primary specs and source)
