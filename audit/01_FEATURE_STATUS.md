# Phase 4: Feature Status Summary (`01_FEATURE_STATUS.md`)

## Status Counts
| Status | Count | Feature IDs |
| :--- | :---: | :--- |
| **WORKING** | 0 | *None verified E2E against live DB/Redis/Neo4j stack in this audit* |
| **PARTIAL** | 9 | F-001, F-002, F-004, F-005, F-011, F-014, F-019, F-020, F-022, F-023 *(Note: 10 items below)* |
| **BROKEN** | 2 | F-016, F-021 (or F-016 + Watcher Ping; see table) |
| **BACKEND ONLY** | 5 | F-003, F-009, F-010, F-012, F-013, F-015? *(see exact table below)* |
| **FRONTEND ONLY** | 0 | — |
| **NOT STARTED** | 0 | — |
| **UNVERIFIED** | 7 | F-006, F-007, F-008, F-015, F-017, F-018, F-019 |

> **Exact Counts from Table Below (Total = 23 Features: F-001..F-023):**
> - **WORKING:** 0
> - **PARTIAL:** 9 (F-001, F-002, F-004, F-005, F-011, F-014, F-020, F-022, F-023)
> - **BROKEN:** 2 (F-016, F-021)
> - **BACKEND ONLY:** 5 (F-003, F-009, F-010, F-012, F-013)
> - **UNVERIFIED:** 7 (F-006, F-007, F-008, F-015, F-017, F-018, F-019)
> - **Completion Formula:** `WORKING / Total = 0 / 23 = 0%` (strict E2E verified); `(WORKING + PARTIAL) / Total = 9 / 23 = 39.1%` (excluding `BACKEND ONLY` and `UNVERIFIED` pending live DB/Redis/Neo4j).

## Feature-by-Feature Ledger

| ID | Feature | Status | Evidence | What Remains / Defects |
| :--- | :--- | :--- | :--- | :--- |
| **F-001** | Organization Registration | **PARTIAL** | `auth.py:123` passes unit tests (`test_auth_api.py`). `apps/web/app/auth/page.tsx:200` reads wrong field `data.organization?.id`. | Fix response field `data.organization_id` in web; verify live Supabase insert. |
| **F-002** | User Login & Profile | **PARTIAL** | `auth.py:230,304` passes unit tests. `auth/page.tsx:177` reads wrong field `data.user?.organization_id`; Google SSO button (`auth/page.tsx:216`) fills hardcoded demo creds. | Fix `data.organization_id` in web; implement real Google/Okta OAuth. |
| **F-003** | Health & Liveness Checks | **BACKEND ONLY** | `health.py:22` (`GET/HEAD /health`, `/api/v1/health`) passes 8 unit tests. | Infra endpoint only; verify against live DBs. |
| **F-004** | Teams & Members Management | **PARTIAL** | `identity.py:61-91,171-247`. Missing `is_org_admin` check on `create_team` & `add_member_to_team`. `list_organization_members` hardcodes `billing-service` (`identity.py:190`). | Add RBAC admin guards; query `user_repo_permissions` for member repos; add UI for `teams/{id}/members`. |
| **F-005** | Employee Invitations & Email | **PARTIAL** | `identity.py:98-164`, `email_service.py` pass unit tests. Missing `is_org_admin` guard on `create_invitation`/`list_invitations`. | Add admin RBAC guard; verify live Brevo SMTP delivery. |
| **F-006** | Device Enrollment & Revocation | **UNVERIFIED** | `identity.py:254-286,319-353`. `revoke_device` lacks admin/owner check; `exchange-code` hardcodes `primary-repo`. | Fix RBAC & repo lookup; test E2E with Desktop HUD & live DB. |
| **F-007** | External Identity Linking | **UNVERIFIED** | `identity.py:293-312`, `identity_service.py:827-900`. | Verify E2E with live Supabase & webhook resolution. |
| **F-008** | User Identity Context | **UNVERIFIED** | `identity.py:40-54`, `App.tsx:80`. Desktop `.env.production` points to wrong URL (`kairo-web-91or.onrender.com`). | Fix `VITE_KAIRO_API_URL` and test E2E. |
| **F-009** | Pre-Retrieval ACL Context Gate | **BACKEND ONLY** | `context.py:22` passes `test_context_and_acl.py`. No UI caller; dashboard calls nonexistent `/context/reconstruct` (`dashboard/page.tsx:740`). | Remove fake `/context/reconstruct` call or implement real endpoint. |
| **F-010** | Handoff Generation & HW-01..05 | **BACKEND ONLY** | `handoff.py:31`, `anomaly_rules.py` (100% branch coverage), `test_benchmark_scenario.py`. `handoff_packages` FK to `users(id)` may fail if dev names/IDs aren't in `users`. | Wire real user IDs for `from_user_id`/`to_user_id`; add UI trigger/view. |
| **F-011** | Role-Scoped Grounded AI Chat | **PARTIAL** | `chat.py:48` passes `test_chat_llm.py`. In `APP_ENV=production`, `generate_768_embedding` fails without OpenAI/Gemini key (`embeddings.py:117`). `match_embeddings` SQL allows empty `org_id` bypass. | Configure embedding provider or support Groq/local; tighten `match_embeddings` RPC; remove `rehypeRaw` XSS risk in `MarkdownRenderer.tsx:15`. |
| **F-012** | Architecture Diagram Parsing | **BACKEND ONLY** | `diagrams.py:21`, `diagram_parser.py`. `Pillow` missing from `requirements.txt`; `rest-endpoints.md` has conflicting specs. | Add `Pillow` or real OCR; align API docs; add UI uploader if needed. |
| **F-013** | Historical Local Git Sync | **BACKEND ONLY** | `sync.py:56`, `cold_start.py` pass `test_sync_api.py` & `test_cold_start.py`. | Verify against live Neo4j & Supabase. |
| **F-014** | 120-Day Cloud Backfill | **PARTIAL** | `sync.py:102,148`. `workers/tasks/backfill_task.py:118-230` uses hardcoded mock PR/Jira/Slack data instead of real APIs! | Implement real GitHub/Jira/Slack API crawlers with OAuth tokens. |
| **F-015** | Graph Decision Lineage | **UNVERIFIED** | `graph.py:24`, `graph_service.py` pass mocked `test_graph_api.py`; `test_graph_real_db.py` skipped (7 tests). | Run against live Neo4j AuraDB. |
| **F-016** | Real-Time Slack Alert Dispatch | **BROKEN** | `alerts.py:34` has SSRF (`request_body.webhook_url` unvalidated) & fake `dispatched=True`. Dashboard calls `/alerts/slack/dispatch` (`dashboard/page.tsx:705,1893`) -> **404** + mismatched payload. | Fix frontend path & payload; add SSRF validation; fail when no webhook URL is configured. |
| **F-017** | Orgs & Continuity Map (SPOF) | **UNVERIFIED** | `team.py:41-131` lacks tenant/admin guards. `team.py:163` passes unit tests. | Add tenant/admin guards on `/organizations*`; test E2E with live DB. |
| **F-018** | Anomaly Feed & Handoff History | **UNVERIFIED** | `team.py:213,250` pass unit tests (`test_team_api.py`). | Verify E2E with live DB & Desktop HUD. |
| **F-019** | Tenant Integrations CRUD | **UNVERIFIED** | `team.py:317-550` pass unit tests. | Verify E2E with live DB. |
| **F-020** | Webhook Ingress (GH/Jira/Linear/GL/Slack) | **PARTIAL** | `webhooks/*.py` pass `test_webhooks.py`, but `test_slack_webhook.py` hangs when Redis is down; `start.sh` & `workers/Dockerfile` omit `-Q ingest,embeddings,alerts,diagram` so Celery workers never consume routed tasks! | Fix Celery worker `-Q` flags; fix `send_task` fail-fast/503 on Redis outage; verify Slack signature before `url_verification`. |
| **F-021** | Slack Noise Filter, Decision & Review Queue | **BROKEN** | `slack_task.py` has 15% coverage in filtered pytest (`test_slack_webhook.py` hung on offline Redis); no API endpoints or UI exist for `decision_review_queue` (`IMPLEMENTATION_NOTES.md:80-82`). | Unblock & run Slack tests; implement review queue API & UI; fix Celery queue routing. |
| **F-022** | Next.js Admin Web Portal | **PARTIAL** | `next build` & `tsc` pass. `next lint` fails; `next 14.2.3` has 5 critical CVEs; `/register` & `/onboarding` render LandingPage; `triggerToolTest` & `handlePingDaemon` fake green success on errors. | Upgrade Next.js; configure ESLint; remove fake success handlers; build real `/register` & `/onboarding` or redirect cleanly. |
| **F-023** | Tauri 2.0 Desktop HUD | **PARTIAL** | `tsc`, `vite build`, `cargo check` pass. `.env.production` points to `kairo-web` instead of `kairo-api`; `main.rs:136` falls back to hardcoded SnapMeet demo data; `install.ps1`/`sh` don't install any binary. | Fix `VITE_KAIRO_API_URL`; remove hardcoded SnapMeet fallback; ship real Tauri installer artifacts; remove `rehypeRaw`. |
