# Production Readiness Findings (`04_FINDINGS.md`)

---

## FND-001 | P0 | Missing Admin & Tenant Authorization on Identity & Organization Endpoints
- **Evidence:**
  - `apps/api/app/api/v1/identity.py:61-140` (`create_team`, `add_member_to_team`, `create_invitation`, `list_invitations`), `278` (`revoke_device`) only use `Depends(get_current_user)` without checking `profile.is_org_admin`.
  - `apps/api/app/api/v1/team.py:41-131` (`create_organization`, `get_organization`, `list_organizations`) do not check `is_org_admin` or `PreRetrievalACL.validate_tenant_access`.
- **Reproduction:** Authenticate as a non-admin developer in Org A; call `GET /api/v1/team/organizations` -> returns all tenant orgs; call `POST /api/v1/identity/invitations` -> creates an invite.
- **Root cause:** Route handlers omitted RBAC (`is_org_admin`) and tenant-scoping checks.
- **User impact:** Privilege escalation within a tenant and cross-tenant organization enumeration.
- **Proposed fix:** Add `require_org_admin` dependency to all admin routes; scope `GET /organizations/{org_id}` to `current_user.organization_id` and restrict `GET /organizations` and `POST /organizations`.
- **Files affected:** `apps/api/app/api/v1/identity.py`, `apps/api/app/api/v1/team.py`, `apps/api/app/core/security.py`
- **Effort:** S | **Confidence:** High

## FND-002 | P0 | Critical CVEs in Next.js 14.2.3 (Middleware Auth Bypass & RCE)
- **Evidence:** `apps/web/package.json:14` (`"next": "14.2.3"`); `pnpm audit --audit-level=high` exited `1` reporting **57 vulnerabilities (5 critical, 24 high)** including `GHSA-f82v-jwr5-mffw` (Authorization Bypass) and Windows Server RCE.
- **Reproduction:** `cd apps/web && pnpm audit --audit-level=high`.
- **Root cause:** Outdated `next` package version pinned in `package.json`.
- **User impact:** Exposed web portal vulnerable to known public exploits.
- **Proposed fix:** Upgrade `next` to patched `14.2.35+` (or `15.x` patched) and `vite` in `apps/desktop` to `6.4.4+`; re-run `pnpm audit`.
- **Files affected:** `apps/web/package.json`, `apps/web/pnpm-lock.yaml`, `apps/desktop/package.json`, `apps/desktop/pnpm-lock.yaml`
- **Effort:** S | **Confidence:** High

## FND-003 | P0 | Celery Workers Never Consume Routed Tasks (`start.sh` & `workers/Dockerfile`)
- **Evidence:** `workers/celery_app.py:62-69` routes all tasks to queues `ingest`, `embeddings`, `alerts`, `diagram`. However, `apps/api/start.sh:13` runs `celery -A workers.celery_app worker --loglevel=info --concurrency=1 &` and `workers/Dockerfile:20` runs `CMD ["celery", "-A", "workers.celery_app", "worker", "--loglevel=info"]` — both omit `-Q ingest,embeddings,alerts,diagram`.
- **Reproduction:** Start API/worker via `start.sh` or `docker-compose up`; trigger any webhook or backfill -> task sits in Redis `ingest` queue forever.
- **Root cause:** Worker startup commands were not updated when `task_routes` were added.
- **User impact:** All asynchronous ingestion, Slack decision extraction, embeddings, alerts, and backfills silently pile up unprocessed in production.
- **Proposed fix:** Add `-Q ingest,embeddings,alerts,diagram` to both `apps/api/start.sh` and `workers/Dockerfile`.
- **Files affected:** `apps/api/start.sh`, `workers/Dockerfile`
- **Effort:** S | **Confidence:** High

## FND-004 | P0 | Desktop HUD Production Build Points to Web URL Instead of API URL
- **Evidence:** `apps/desktop/.env.production:1`, `apps/desktop/.env.example:5`, `apps/desktop/src/App.tsx:10`, `apps/desktop/src/components/ChatAssistant.tsx:24` all default `VITE_KAIRO_API_URL` to `https://kairo-web-91or.onrender.com/api/v1` (the Next.js web portal), whereas `apps/web/app/api-config.ts:14` and `apps/web/public/install.ps1:7` use `https://kairo-api-ufca.onrender.com/api/v1`.
- **Reproduction:** Build `apps/desktop` with `.env.production` and attempt login -> requests hit Next.js frontend and return 404.
- **Root cause:** Copy-paste of `WEB_APP_URL` into `VITE_KAIRO_API_URL`.
- **User impact:** Desktop HUD cannot authenticate or fetch any data in production builds.
- **Proposed fix:** Update `VITE_KAIRO_API_URL` in `.env.production`, `.env.example`, `App.tsx`, and `ChatAssistant.tsx` to `https://kairo-api-ufca.onrender.com/api/v1`.
- **Files affected:** `apps/desktop/.env.production`, `apps/desktop/.env.example`, `apps/desktop/src/App.tsx`, `apps/desktop/src/components/ChatAssistant.tsx`
- **Effort:** S | **Confidence:** High

## FND-005 | P0 | Production Embeddings Pipeline Fails Without OpenAI/Gemini Keys
- **Evidence:** `workers/tasks/embeddings.py:117-122` raises `RuntimeError` in `APP_ENV=production` unless `OPENAI_API_KEY` or `GEMINI_API_KEY` is set. Root `.env` has both empty (`len=0`) and `render.yaml` only provisions `GROQ_API_KEY`. `apps/api/app/api/v1/chat.py:76` catches this and silently falls back to non-vector `.limit(5)` table scan.
- **Reproduction:** Set `APP_ENV=production` with only `GROQ_API_KEY`; call `generate_768_embedding("test")` -> `RuntimeError`.
- **Root cause:** Production guard requires OpenAI/Gemini, which aren't configured in `render.yaml` or `.env`.
- **User impact:** Semantic vector search (`pgvector`) is broken in production; worker embedding tasks crash.
- **Proposed fix:** Provision `GEMINI_API_KEY` or `OPENAI_API_KEY` in `render.yaml`/production env, or integrate `fastembed` (already in `requirements.txt:16`) as a real local 768-dim embedding provider.
- **Files affected:** `workers/tasks/embeddings.py`, `render.yaml`
- **Effort:** M | **Confidence:** High

## FND-006 | P0 | SSRF Vulnerability & Fake `dispatched=True` in Alerts Endpoint
- **Evidence:** `apps/api/app/api/v1/alerts.py:24,54,62` accepts arbitrary `request_body.webhook_url` and executes `httpx.AsyncClient.post(target_url, ...)` with no URL/IP validation. Also `alerts.py:76-77` and `workers/tasks/alerts.py:59` set `dispatched = True` when `target_url` is empty.
- **Reproduction:** `POST /api/v1/alerts/dispatch` with `webhook_url: "http://169.254.169.254/latest/meta-data/"`.
- **Root cause:** Missing SSRF allowlist/private-IP blocking and test shortcut left in production code.
- **User impact:** Attackers can probe internal cloud metadata/services; admins get false confirmation that Slack alerts were sent.
- **Proposed fix:** Validate `webhook_url` against `https://hooks.slack.com/` (and block private/loopback/link-local IPs); return `dispatched=False` (or 400) if no webhook URL is configured.
- **Files affected:** `apps/api/app/api/v1/alerts.py`, `workers/tasks/alerts.py`
- **Effort:** S | **Confidence:** High

## FND-007 | P0 | `match_embeddings` SQL RPC Allows Empty `filter_organization_id` Tenant Bypass
- **Evidence:** `db/migrations/006_vector_similarity_search.sql:22,34` defines `SECURITY DEFINER` function `match_embeddings` with `WHERE (filter_organization_id = '' OR embeddings.organization_id = filter_organization_id)`.
- **Reproduction:** Call `db.rpc("match_embeddings", {"query_embedding": vec, "filter_organization_id": ""})` -> returns embeddings across ALL tenants.
- **Root cause:** Permissive default `''` bypasses `organization_id` filter inside a `SECURITY DEFINER` function.
- **User impact:** Cross-tenant vector data leak if any caller passes an empty org ID.
- **Proposed fix:** Make `filter_organization_id` mandatory (raise exception if empty/null) in a new migration `007_*.sql`.
- **Files affected:** `db/migrations/006_vector_similarity_search.sql` (new migration `007`)
- **Effort:** S | **Confidence:** High

## FND-008 | P0 | Raw HTML XSS Surface in Desktop HUD `MarkdownRenderer`
- **Evidence:** `apps/desktop/src/components/MarkdownRenderer.tsx:4,15` imports and enables `rehypeRaw` on `ReactMarkdown` rendering LLM and ingested content.
- **Reproduction:** Render a commit message or LLM response containing `<img src=x onerror=alert(1)>` inside `MarkdownRenderer`.
- **Root cause:** `rehype-raw` parses raw HTML without `rehype-sanitize`.
- **User impact:** Stored/prompt-injected XSS inside the Tauri desktop application.
- **Proposed fix:** Remove `rehypeRaw` (or add `rehype-sanitize` with a strict schema).
- **Files affected:** `apps/desktop/src/components/MarkdownRenderer.tsx`, `apps/desktop/package.json`
- **Effort:** S | **Confidence:** High

## FND-009 | P1 | Dashboard Calls Nonexistent Endpoints & Fakes Green Success on Errors
- **Evidence:**
  - `apps/web/app/dashboard/page.tsx:705,1893` calls `POST /api/v1/alerts/slack/dispatch` (backend is `POST /api/v1/alerts/dispatch`, `alerts.py:34`) with mismatched schema (`channel` instead of `task_key`, `repo_id`, full `AnomalyRuleResult`).
  - `apps/web/app/dashboard/page.tsx:740,1951` calls `POST /api/v1/context/reconstruct` (does not exist in `context.py`).
  - `apps/web/app/dashboard/page.tsx:568-571` (`triggerToolTest`) and `756-760` (`handlePingDaemon`) display `✓` green success even on HTTP 401/404/500 or network exceptions.
- **Reproduction:** Click "Test Webhook", "Dispatch Test Slack Alert", or "Ping Daemon" in `/dashboard`.
- **Root cause:** Frontend mock/demo error handlers were never replaced with real error reporting, and backend routes diverged.
- **User impact:** Admins are misled into believing webhooks, Slack alerts, and the Git daemon are working when requests are failing with 401/404.
- **Proposed fix:** Fix `/alerts/dispatch` path and payload; implement or remove `/context/reconstruct`; display actual HTTP errors in red in `triggerToolTest` and `handlePingDaemon`.
- **Files affected:** `apps/web/app/dashboard/page.tsx`
- **Effort:** M | **Confidence:** High

## FND-010 | P1 | 120-Day Cloud Backfill Is Hardcoded Mock Data
- **Evidence:** `workers/tasks/backfill_task.py:118-131` (`_backfill_github_prs`), `172-184` (`_backfill_jira_issues`), `220-230` (`_backfill_slack_threads`) all iterate over hardcoded sample arrays (`prs_data`, `issues_data`, `sample_threads`) instead of calling GitHub, Jira, or Slack APIs.
- **Reproduction:** Trigger `POST /api/v1/sync/cloud` -> worker writes fake `BILL-1..5` and `BILL-101` records to Neo4j.
- **Root cause:** Placeholder crawler logic shipped as production backfill.
- **User impact:** Cloud backfill does not ingest real customer repositories, tickets, or Slack history.
- **Proposed fix:** Implement real paginated `httpx` clients using per-org OAuth tokens for GitHub, Jira, and Slack, or gate/mark the endpoint as unimplemented until OAuth tokens are stored.
- **Files affected:** `workers/tasks/backfill_task.py`
- **Effort:** L | **Confidence:** High

## FND-011 | P1 | Hardcoded `allowed_repos` & Org ID Mismatches in Auth & Identity
- **Evidence:**
  - `apps/api/app/api/v1/identity.py:190` hardcodes `"allowed_repos": [f"{profile.organization_id}/billing-service"]` in `list_organization_members`.
  - `apps/api/app/api/v1/identity.py:344-345` hardcodes `is_org_admin: False` and `allowed_repos: [f"{org_id}/primary-repo"]` in `exchange_device_authorization_code`.
  - `apps/web/app/auth/page.tsx:177,200` reads `data.user?.organization_id` / `data.organization?.id`, whereas `AuthResponse` (`auth.py:95-104`) returns top-level `data.organization_id`.
- **Reproduction:** Register or log in via `/auth` -> `kairo_org_id` is not saved to `localStorage`; list members -> all DB users show `billing-service`.
- **Root cause:** Incomplete DB wiring in `identity.py` and schema drift in `auth/page.tsx`.
- **User impact:** Wrong repository permissions displayed/issued and missing org ID in `localStorage`.
- **Proposed fix:** Query `user_repo_permissions` and `users.is_org_admin` in `identity.py`; read `data.organization_id` in `auth/page.tsx`.
- **Files affected:** `apps/api/app/api/v1/identity.py`, `apps/web/app/auth/page.tsx`
- **Effort:** S | **Confidence:** High

## FND-012 | P1 | Slack Webhook Blocks/Hangs on Offline Redis & Answers `url_verification` Before Signature Check
- **Evidence:**
  - `apps/api/app/api/v1/webhooks/slack.py:78-86` handles `url_verification` before `verify_slack_signature` (lines 89-102).
  - Running `test_slack_webhook_valid_event_accepted_and_deduplicated` hung >120s when Redis (`localhost:6379`) was offline because `celery_app.send_task` retries broker connection indefinitely by default, violating the `< 3s` Slack SLA. Also `slack.py:137-141` catches send failure and still returns `202 Accepted`.
- **Reproduction:** Run `pytest apps/api/tests/test_slack_webhook.py` without Redis running.
- **Root cause:** `celery_app.send_task` lacks `retry=False` / short broker connection timeout; `slack.py` swallows dispatch failure.
- **User impact:** Slack webhook times out (>3s) or silently drops events during Redis outages.
- **Proposed fix:** Verify Slack signature before `url_verification`; configure `broker_transport_options={"max_retries": 1, "socket_timeout": 1.0}` and `retry=False` on `send_task`; return 503 if enqueue fails.
- **Files affected:** `apps/api/app/api/v1/webhooks/slack.py`, `workers/celery_app.py`
- **Effort:** S | **Confidence:** High

## FND-013 | P1 | Desktop Installer Scripts & Google OAuth Button Are Non-Functional Stubs
- **Evidence:**
  - `apps/web/public/install.ps1` and `install.sh` only write `~/.kairo/config.json` and print `[SUCCESS] Starting KAIRO Desktop HUD daemon...` without downloading or installing any Tauri binary.
  - `apps/web/app/auth/page.tsx:216-219` `handleGoogleLogin` ("Sign in with Google") populates `admin@snapmeet.com` / `KairoEnterprise2026!`.
  - `apps/web/app/register/page.tsx` and `apps/web/app/onboarding/page.tsx` render `<LandingPage />` instead of registration/onboarding flows.
  - `apps/desktop/src-tauri/src/main.rs:135-144` falls back to hardcoded SnapMeet (`billing-service`, `BILL-204`) when not in a git repo.
- **Reproduction:** Inspect files above or click "Sign in with Google" on `/auth`.
- **Root cause:** Demo/prototype scaffolding left in production paths.
- **User impact:** Users cannot actually install the desktop app via the script or sign in with Google OAuth.
- **Proposed fix:** Host/link real Tauri `.msi`/`.dmg`/`.AppImage` installers; implement real OAuth or remove the fake Google button; wire `/register` to `/auth?mode=register`; remove SnapMeet fallback in `main.rs`.
- **Files affected:** `apps/web/public/install.ps1`, `apps/web/public/install.sh`, `apps/web/app/auth/page.tsx`, `apps/web/app/register/page.tsx`, `apps/web/app/onboarding/page.tsx`, `apps/desktop/src-tauri/src/main.rs`
- **Effort:** L | **Confidence:** High

## FND-014 | P2 | Backend Test Coverage Below 85% Gate & `.venv` Missing Dependencies
- **Evidence:** `.\.venv\Scripts\pytest.exe` failed collection with `ModuleNotFoundError: No module named 'supabase'`. Global Python filtered pytest (`--ignore=test_slack_webhook.py`) achieved **75.62%** coverage (failed `--cov-fail-under=85`), with `llm_service.py` at 47%, `identity_service.py` at 72%, `slack_task.py` at 15%.
- **Reproduction:** Run `pytest` in `.venv` or with `--ignore=test_slack_webhook.py`.
- **Root cause:** `.venv` out of sync with `requirements.txt`; `test_slack_webhook.py` relies on live Redis or hangs; low unit coverage on `llm_service.py`.
- **User impact:** CI/local quality gate mismatch and blind spots in LLM/identity error paths.
- **Proposed fix:** Sync `.venv` with `requirements.txt`; mock `celery_app.send_task` and Redis in `test_slack_webhook.py`; add unit tests for `llm_service.py` and `identity_service.py`.
- **Files affected:** `apps/api/tests/test_slack_webhook.py`, `apps/api/tests/test_chat_llm.py`, `apps/api/requirements.txt`
- **Effort:** M | **Confidence:** High

## FND-015 | P2 | Web ESLint Broken, Missing `Pillow` in `requirements.txt`, and Lockfile/Package Manager Drift
- **Evidence:**
  - `cd apps/web && pnpm lint` exited `1` (interactive prompt; no `.eslintrc.json`).
  - `cv_pipeline/diagram_parser.py:47` imports `PIL` (`Pillow`), which is absent from `apps/api/requirements.txt`.
  - Both `package-lock.json` and `pnpm-lock.yaml` exist in `apps/web` and `apps/desktop`; `ci.yml` & `Dockerfile` use `npm` (`node:18-alpine`), while `AGENTS.md` mandates `pnpm` (`Node 20`).
  - `apps/api/app/api/v1/handoff.py:127-146` may fail FK constraint on `handoff_packages.from_user_id`/`to_user_id` (`db/migrations/001_initial_schema.sql:111-112`) if developer names aren't valid `users.id` rows.
- **Reproduction:** Run `pnpm lint` in `apps/web`; inspect `requirements.txt`.
- **Root cause:** Toolchain and dependency drift across docs, CI, Docker, and code.
- **User impact:** Non-reproducible builds, failing lint in CI if run, and silent image-parsing / handoff-persistence failures.
- **Proposed fix:** Add `.eslintrc.json` to `apps/web`; add `Pillow` to `apps/api/requirements.txt`; standardize on `pnpm` + Node 20 across `ci.yml` and `Dockerfile`, removing `package-lock.json`; resolve canonical `users.id` in `handoff.py`.
- **Files affected:** `apps/web/.eslintrc.json`, `apps/api/requirements.txt`, `.github/workflows/ci.yml`, `apps/web/Dockerfile`, `apps/api/app/api/v1/handoff.py`
- **Effort:** M | **Confidence:** High

## FND-016 | P2 | Missing `decision_review_queue` API/UI, `gdpr_erasure.py`, `resilience.py`, and Stale/Broken Docs
- **Evidence:**
  - `IMPLEMENTATION_NOTES.md:80-85` confirms no UI/API for `decision_review_queue` or multi-tenant Slack OAuth.
  - `AGENTS.md` references `app/services/gdpr_erasure.py`, `app/core/resilience.py`, and `alembic upgrade head` — none exist.
  - `docs/README.md:5` links to missing `ARCHITECTURE.md`, `SECURITY.md`, `LICENSE`.
  - `docs/03-api-and-contracts/rest-endpoints.md` has duplicate/conflicting `POST /api/v1/diagrams/parse` specs (§6 vs §12).
  - `render.yaml:55` and `config.py:115` hardcode personal email `adityaeeshan5230@gmail.com` as default `SMTP_FROM_EMAIL`.
- **Reproduction:** `Test-Path` checks and doc inspection.
- **Root cause:** Aspirational docs and personal defaults left in config.
- **User impact:** Operational confusion, missing GDPR deletion capability, and unprofessional sender email default.
- **Proposed fix:** Implement `decision_review_queue` endpoints/UI and `gdpr_erasure.py` (or update `AGENTS.md`/`docs/` to match reality); change default `SMTP_FROM_EMAIL` to `noreply@kairo.dev`.
- **Files affected:** `AGENTS.md`, `docs/`, `render.yaml`, `apps/api/app/core/config.py`
- **Effort:** M | **Confidence:** High
