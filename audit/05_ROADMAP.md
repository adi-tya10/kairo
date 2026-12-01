# Prioritized Execution Roadmap (`05_ROADMAP.md`)

> Ordered by dependency and severity. Do not start implementation until approved.

## Milestone 1: P0 Security & Production Blockers (Must Fix Before Any Deploy)
1. **Task M1.1 — Enforce Admin & Tenant RBAC on Identity and Team Endpoints** (`FND-001`)
   - **Dependencies:** None
   - **Steps:** Add `require_org_admin` dependency in `security.py`; apply to `identity.py` (`create_team`, `add_member_to_team`, `create_invitation`, `list_invitations`, `revoke_device`) and `team.py` (`/organizations*`); scope `GET /organizations/{org_id}` to caller's `organization_id`.
   - **Acceptance Criteria:** Non-admin receives `403 Forbidden` on admin routes; cross-tenant `/organizations` access returns `403`.
   - **How to Test:** Add negative RBAC & cross-tenant tests in `test_enterprise_identity.py` and `test_team_organizations.py`.
   - **Effort:** S

2. **Task M1.2 — Upgrade Next.js & Vite to Patched Versions** (`FND-002`)
   - **Dependencies:** None
   - **Steps:** Upgrade `next` in `apps/web/package.json` to `>=14.2.35` (or `15.x` patched) and `vite` in `apps/desktop/package.json` to `>=6.4.4`; regenerate `pnpm-lock.yaml`; run `pnpm build` and `pnpm audit --audit-level=high`.
   - **Acceptance Criteria:** `pnpm audit --audit-level=high` exits `0` with 0 critical/high vulnerabilities; `pnpm build` passes.
   - **How to Test:** `cd apps/web && pnpm audit --audit-level=high && pnpm build`.
   - **Effort:** S

3. **Task M1.3 — Fix Celery Worker Queue Consumption & Redis Fail-Fast** (`FND-003`, `FND-012`)
   - **Dependencies:** None
   - **Steps:** Add `-Q ingest,embeddings,alerts,diagram` to `apps/api/start.sh` and `workers/Dockerfile`; configure short broker connect timeout/no-retry on `send_task` in `celery_app.py`; move Slack signature check before `url_verification` in `slack.py` and return `503` if broker enqueue fails.
   - **Acceptance Criteria:** Celery worker consumes all 4 queues; Slack webhook responds `<1s` even if Redis is down.
   - **How to Test:** Run `pytest apps/api/tests/test_slack_webhook.py` without Redis running (must not hang).
   - **Effort:** S

4. **Task M1.4 — Fix Desktop HUD Production API URL & Remove XSS `rehypeRaw`** (`FND-004`, `FND-008`)
   - **Dependencies:** None
   - **Steps:** Point `VITE_KAIRO_API_URL` in `apps/desktop/.env.production`, `.env.example`, `App.tsx`, and `ChatAssistant.tsx` to `https://kairo-api-ufca.onrender.com/api/v1`; remove `rehypeRaw` (or add `rehype-sanitize`) in `MarkdownRenderer.tsx`.
   - **Acceptance Criteria:** Desktop production build targets API gateway; raw `<script>`/`<img onerror>` in markdown is escaped, not executed.
   - **How to Test:** `cd apps/desktop && pnpm build`; unit/manual test XSS payload in `MarkdownRenderer`.
   - **Effort:** S

5. **Task M1.5 — Harden Alerts SSRF, `match_embeddings` Tenant Guard & Prod Embeddings** (`FND-005`, `FND-006`, `FND-007`)
   - **Dependencies:** None
   - **Steps:** Validate `webhook_url` in `alerts.py` (HTTPS Slack webhook allowlist + block private IPs) and remove fake `dispatched=True` fallback; add SQL migration `007` requiring non-empty `filter_organization_id` in `match_embeddings`; configure `GEMINI_API_KEY` or `fastembed` in `embeddings.py` + `render.yaml`.
   - **Acceptance Criteria:** SSRF URLs rejected with `400`; `match_embeddings` rejects empty `filter_organization_id`; `generate_768_embedding` works in `APP_ENV=production`.
   - **How to Test:** Unit tests for SSRF rejection, empty `webhook_url` (`dispatched=False`), and production embedding generation.
   - **Effort:** M

## Milestone 2: P1 Core Feature Completion & Contract Alignment
6. **Task M2.1 — Fix Web Dashboard & Auth Contract Mismatches and Fake Success UI** (`FND-009`, `FND-011`)
   - **Dependencies:** M1.5
   - **Steps:** Fix `/alerts/slack/dispatch` -> `/alerts/dispatch` with full schema; remove/implement `/context/reconstruct`; show real errors in `triggerToolTest` and `handlePingDaemon`; fix `data.organization_id` in `auth/page.tsx`; query real `user_repo_permissions` & `is_org_admin` in `identity.py` (`list_organization_members`, `exchange_device_authorization_code`).
   - **Acceptance Criteria:** Zero 404s or fake `✓` badges on failed requests; `kairo_org_id` stored on login/register; accurate `allowed_repos` returned.
   - **How to Test:** Integration test + browser E2E on `/auth` and `/dashboard`.
   - **Effort:** M

7. **Task M2.2 — Replace Mocked Cloud Backfill & Installer/OAuth Stubs** (`FND-010`, `FND-013`)
   - **Dependencies:** M1.3
   - **Steps:** Implement real GitHub/Jira/Slack OAuth token storage & paginated API crawlers in `backfill_task.py` (or explicitly disable `ENABLE_HISTORICAL_BACKFILL` until ready); replace hardcoded Google demo login in `auth/page.tsx` with real OAuth; build real `/register` & `/onboarding` pages; remove hardcoded SnapMeet fallback in `main.rs`; publish real Tauri binaries for `install.ps1`/`install.sh`.
   - **Acceptance Criteria:** Cloud backfill fetches real customer data; no demo credentials or fake installer scripts in production UI.
   - **How to Test:** Contract tests with mocked GitHub/Jira/Slack HTTP responses; Tauri build & install test.
   - **Effort:** L

## Milestone 3: P2 Reliability, Tests, Tooling & Operations
8. **Task M3.1 — Fix Backend Test Suite, Coverage >= 85%, and Lint/Lockfile Parity** (`FND-014`, `FND-015`)
   - **Dependencies:** M1.3
   - **Steps:** Sync `.venv` with `requirements.txt` (plus `Pillow`); mock Redis/Celery in `test_slack_webhook.py`; add unit tests for `llm_service.py` & `identity_service.py` to reach >= 85% coverage; add `.eslintrc.json` to `apps/web`; standardize on `pnpm` + Node 20 in `ci.yml` & `Dockerfile` and remove `package-lock.json`; resolve `users.id` FK in `handoff.py`.
   - **Acceptance Criteria:** `pytest --cov-fail-under=85`, `ruff`, `mypy`, `pnpm lint`, `pnpm type-check`, `pnpm build` all pass cleanly.
   - **How to Test:** Run full CI pipeline locally.
   - **Effort:** M

9. **Task M3.2 — Implement Missing Operational/Compliance Features & Sync Docs** (`FND-016`)
   - **Dependencies:** M2.1
   - **Steps:** Implement `decision_review_queue` API/UI and `gdpr_erasure.py` (or update `AGENTS.md` scope); change default `SMTP_FROM_EMAIL` from personal Gmail; fix broken doc links and duplicate `diagrams/parse` spec.
   - **Acceptance Criteria:** Docs match code 100%; no personal email in `render.yaml`/`config.py`.
   - **How to Test:** Doc link check & review queue integration tests.
   - **Effort:** M
