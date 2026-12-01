# Production Readiness Checklist (`06_PRODUCTION_CHECKLIST.md`)

## Verdict: **NO-GO**

### Blocking Reasons
1. **Critical Security & AuthZ Holes (`FND-001`, `FND-002`, `FND-006`, `FND-007`, `FND-008`):** Missing admin RBAC on team/invitation/device-revoke endpoints; cross-tenant `/team/organizations` listing; `next 14.2.3` has 5 critical CVEs (incl. Middleware Auth Bypass); SSRF on `/alerts/dispatch` `webhook_url`; `match_embeddings` allows empty `filter_organization_id` bypass; `rehypeRaw` XSS in Desktop HUD.
2. **Broken Production Workers & Embeddings (`FND-003`, `FND-005`, `FND-012`):** `start.sh` and `workers/Dockerfile` omit `-Q ingest,embeddings,alerts,diagram` so Celery workers never consume routed tasks; `generate_768_embedding` raises `RuntimeError` in production without OpenAI/Gemini keys (missing in `.env` and `render.yaml`); Slack webhook hangs when Redis is offline.
3. **Broken Core Client-Server & Mocked Pipelines (`FND-004`, `FND-009`, `FND-010`, `FND-013`):** Desktop `.env.production` points to `kairo-web` instead of `kairo-api`; Dashboard calls 404 endpoints (`/alerts/slack/dispatch`, `/context/reconstruct`) and fakes green `✓` success; 120-day cloud backfill is hardcoded mock data; installer scripts don't install any binary.
4. **Quality Gates Failing (`FND-014`, `FND-015`):** `.venv` missing `supabase`; `test_slack_webhook.py` hangs offline; filtered coverage is 75.62% (< 85% gate); `apps/web` `pnpm lint` exits 1.

---

## Detailed Checklist

| Category | Check | Result | Evidence |
| :--- | :--- | :---: | :--- |
| **Security** | Admin RBAC enforced on all admin endpoints | **FAIL** | `identity.py:61-140,278` & `team.py:41-131` lack `is_org_admin` / tenant checks (`FND-001`). |
| **Security** | Tenant isolation (`organization_id`) on all DB/RPCs | **FAIL** | `team.py:89-131` exposes all orgs; `006_vector_similarity_search.sql:34` allows `''` bypass (`FND-007`). |
| **Security** | SSRF / XSS protections | **FAIL** | `alerts.py:24,62` unvalidated `webhook_url`; `MarkdownRenderer.tsx:15` `rehypeRaw` (`FND-006`, `FND-008`). |
| **Security** | Dependency vulnerability scans (`pnpm audit`, `pip-audit`) | **FAIL / UNVERIFIED** | `apps/web` `pnpm audit`: 57 vulns (5 critical, 24 high); `apps/desktop`: 11 vulns (2 high); `pip-audit` hung >60s (UNVERIFIED). |
| **Security** | No secrets committed in git history | **PASS** | `git log --all --oneline -- .env` empty; `.gitignore:50-52` ignores `.env*`. |
| **Security** | Webhook HMAC verification | **PARTIAL** | GitHub/Jira/Linear/GitLab verify before parsing; Slack `url_verification` runs before signature check (`slack.py:78-86`). |
| **Backend** | Ruff & Mypy pass | **PASS** | `ruff check` exit 0; `mypy` exit 0 (92 files). |
| **Backend** | Pytest suite & >=85% coverage | **FAIL** | `.venv` missing `supabase`; `test_slack_webhook.py` hangs offline; filtered run 173 passed, 8 skipped, 75.62% cov (<85%). |
| **Workers** | Celery queue consumption & Redis resilience | **FAIL** | `start.sh:13` & `workers/Dockerfile:20` omit `-Q ingest,embeddings,alerts,diagram`; `send_task` hangs offline (`FND-003`, `FND-012`). |
| **Workers** | 120-day cloud backfill uses real APIs | **FAIL** | `workers/tasks/backfill_task.py:118-230` returns hardcoded mock arrays (`FND-010`). |
| **Frontend** | Web `tsc`, `next build`, `next lint` | **PARTIAL** | `tsc` exit 0, `next build` exit 0, `next lint` exit 1 (no `.eslintrc.json`). |
| **Frontend** | Web API contracts & error handling | **FAIL** | 404 calls (`/alerts/slack/dispatch`, `/context/reconstruct`), fake `✓` on error, wrong `org_id` key (`FND-009`, `FND-011`). |
| **Desktop** | `tsc`, `vite build`, `cargo check` | **PASS** | All 3 exited 0 (note 518 kB Vite chunk warning). |
| **Desktop** | Production API URL & real installer | **FAIL** | `.env.production` points to `kairo-web` (`FND-004`); `install.ps1`/`.sh` don't install binary (`FND-013`). |
| **Live E2E** | Live stack (`uvicorn` + `celery` + `next` + DBs) | **UNVERIFIED** | Not started against `.env` (points to live production Supabase/Neo4j/Redis). |
