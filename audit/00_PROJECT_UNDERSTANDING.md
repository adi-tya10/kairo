# KAIRO — Project Understanding (Phase 0)

> **Audit Scope:** Read-only production-readiness audit. Claims below are sourced from repository documentation (`README.md`, `GOAL.md`, `AGENTS.md`, `IMPLEMENTATION_NOTES.md`, `CHANGELOG.md`, `CONTRIBUTING.md`, `.env.example`, `docker-compose.yml`, `render.yaml`, `.github/workflows/ci.yml`, `docs/`). Where docs disagree, both claims are recorded.

---

## 1. Objective
**KAIRO** is an enterprise AI-powered work continuity and temporal knowledge engine (`README.md:1`, `GOAL.md:35`). Its stated objective is to eliminate engineering context loss during developer transitions, offboarding, and team reassignments by continuously aggregating cross-tool engineering activity (Jira/Linear, GitHub/GitLab, Slack, Notion/diagrams) into a permission-aware temporal knowledge graph and generating citation-backed handoff briefings, deterministic anomaly alerts (`HW-01`..`HW-05`), and role-scoped Q&A (`README.md:17-30`, `GOAL.md:37-51`).

## 2. Target Users & User Roles
| Role | Primary Surface | Responsibilities & Access | Source |
| :--- | :--- | :--- | :--- |
| **Company Admin / CTO** | Web Portal (`apps/web`, Next.js 14) | Day-0 org signup, tool OAuth/setup (GitHub, Jira, Slack), team invites, installer distribution. `is_org_admin = true`. | `GOAL.md:87-100`, `docs/03-api-and-contracts/rest-endpoints.md:34` |
| **Developer / Employee** | Desktop HUD (`apps/desktop`, Tauri 2.0) | First-time onboarding via invite token + tool linking; passive `.git/HEAD` tracking; on-demand handoff drawer & grounded Q&A scoped strictly to `allowed_repos`. | `GOAL.md:104-145` |
| **Engineering Manager / Lead** | Web Portal (`apps/web`) | Ongoing visibility: Team Continuity Map (SPOF), Active Anomaly Feed, Handoff History. | `GOAL.md:148-152` |
| **External Systems (Webhooks)** | FastAPI Ingress (`/api/v1/webhooks/*`) | Automated event delivery (GitHub, Jira, Linear, GitLab, Slack) authenticated via HMAC signatures / tokens. | `docs/03-api-and-contracts/webhooks.md:12-18` |

## 3. Core User Journeys
1. **Admin Day-0 Onboarding:** Admin registers org (`POST /api/v1/auth/register`) -> connects GitHub/Jira/Slack/repos/channels/projects -> triggers historical/cloud backfill -> sends invite links to developers (`GOAL.md:87-98`, `docs/03-api-and-contracts/rest-endpoints.md:12-37, 372-379`).
2. **Developer Onboarding & Device Enrollment:** Developer downloads desktop installer -> redeems invite token (`POST /api/v1/identity/invitations/accept`) -> enrolls device (`POST /api/v1/identity/devices/enroll`) -> links external tool handles (`POST /api/v1/identity/links`) -> HUD floats on screen (`GOAL.md:104-113`, `docs/03-api-and-contracts/04-enterprise-identity-and-provisioning.md:54-67`).
3. **Passive Context Detection:** Tauri Rust `notify` watcher monitors `.git/HEAD` and `.git/config` -> extracts repo & ticket key -> queries backend (`/api/v1/context/work-items/{external_id}`) (`GOAL.md:156-175`, `docs/01-architecture-and-system/desktop-overlay-and-access-control.md:48-73`).
4. **Handoff Trigger & Briefing:** Jira reassignment or manual request triggers `POST /api/v1/handoff/generate` -> evaluates deterministic rules `HW-01`..`HW-05` -> synthesizes cited Executive Briefing & Day-1 Checklist -> optionally dispatches Slack alert (`GOAL.md:131-143`, `docs/03-api-and-contracts/rest-endpoints.md:108-151, 301-325`).
5. **Pre-Retrieval ACL Grounded Q&A:** Developer asks question in Desktop HUD (`POST /api/v1/chat/query`) -> JWT + `PreRetrievalACL` checks `organization_id` and `allowed_repos` -> returns 403 if unauthorized (LLM not called) or queries pgvector + Neo4j -> returns cited answer (`GOAL.md:192-208`, `docs/03-api-and-contracts/rest-endpoints.md:385-411`).
6. **Slack Decision Extraction & Cloud Backfill:** Inbound Slack Events API (`POST /api/v1/webhooks/slack`) -> 3-layer noise filter -> LLM decision extraction with daily spend cap -> `>= 0.70` writes to Neo4j, `< 0.70` routes to `decision_review_queue`. 120-day cloud backfill (`POST /api/v1/sync/cloud`) (`IMPLEMENTATION_NOTES.md:25-73`, `CHANGELOG.md:36-42`).

## 4. Documented Architecture & Tech Stack
- **Backend API:** FastAPI (Python 3.11+), Pydantic v2, `uvicorn`, `uv` (`README.md:75`, `GOAL.md:269`).
- **Background Workers:** Celery 5.x + Redis (queues: `ingest`, `embeddings`, `alerts`, `diagram`) (`README.md:44,77`).
- **Databases:** Dual-store — Supabase PostgreSQL 16 + `pgvector` (768-dim) for relational identity/events/embeddings/handoffs, and Neo4j AuraDB 5.20+ for temporal provenance/decision lineage (`README.md:78-79`, `GOAL.md:271-272`).
- **Web Portal:** Next.js 14 App Router + TypeScript + Tailwind CSS + shadcn/ui (`README.md:72-74`, `GOAL.md:268`).
- **Desktop Client:** Tauri 2.0 (Rust + React 18 + TypeScript + Tailwind CSS + Framer Motion) (`GOAL.md:267`).
- **AI / Embeddings / CV:** Groq / Google Gemini / OpenAI / offline fallback; `fastembed` / Gemini / OpenAI 768-dim embeddings; PIL/OCR (target OpenCV + PaddleOCR) (`README.md:80-82`, `apps/api/requirements.txt:16`).
- **Deploy Targets:** Docker Compose (`docker-compose.yml`), Render (`render.yaml`), GitHub Actions CI (`.github/workflows/ci.yml`).

## 5. External Integrations (Documented)
- **GitHub** (Webhooks + Teams/Repo permissions + Backfill)
- **Jira Cloud** (Webhooks + Permissions + Backfill)
- **Linear** (Webhooks)
- **GitLab** (Webhooks)
- **Slack** (Events API webhooks + Incoming Webhook alerts + Bot API replies/history)
- **Brevo SMTP** (`smtp-relay.brevo.com:587` for invite emails, `render.yaml:46-57`)
- **Supabase** (PostgreSQL + Auth/Service Role)
- **Neo4j AuraDB**
- **Upstash / Redis**
- **LLM Providers:** Groq, Google Gemini, OpenAI

## 6. Numbered Feature List (from Documentation)
- **F-001:** Organization Registration (`POST /api/v1/auth/register`) — `rest-endpoints.md:12`
- **F-002:** User Login & Rate-Limited Auth (`POST /api/v1/auth/login`, `GET /api/v1/auth/me`) — `rest-endpoints.md:39-66`, `CHANGELOG.md:81`
- **F-003:** Health & Liveness Checks (`GET/HEAD /health`, `/api/v1/health`) — `rest-endpoints.md:70-84`, `CHANGELOG.md:58`
- **F-004:** Enterprise Identity: Teams & Membership (`POST/GET /api/v1/identity/teams`, `POST .../members`) — `04-enterprise-identity-and-provisioning.md:49-53`
- **F-005:** Employee Invitations & Brevo Email Dispatch (`POST/GET /api/v1/identity/invitations`, `POST .../accept`) — `04-enterprise-identity-and-provisioning.md:54-58`, `CHANGELOG.md:56`
- **F-006:** Desktop Device Enrollment & Revocation (`POST/GET /api/v1/identity/devices*`, `POST .../revoke`) — `04-enterprise-identity-and-provisioning.md:59-63`
- **F-007:** Cross-Tool External Identity Linking (`POST/GET /api/v1/identity/links`) — `04-enterprise-identity-and-provisioning.md:64-67`
- **F-008:** User Context Retrieval (`GET /api/v1/me/context` or `/api/v1/identity/me`) — `04-enterprise-identity-and-provisioning.md:45-48`
- **F-009:** Pre-Retrieval ACL Context Gate (`GET /api/v1/context/work-items/{external_id}`) — `rest-endpoints.md:88-102`
- **F-010:** Grounded Handoff Generation & Deterministic Anomaly Radar (`HW-01`..`HW-05`, `POST /api/v1/handoff/generate`) — `rest-endpoints.md:106-151`, `GOAL.md:238-250`
- **F-011:** Role-Scoped Grounded AI Chat (`POST /api/v1/chat/query`) — `rest-endpoints.md:155-177, 383-411`
- **F-012:** Architecture Diagram Parsing (`POST /api/v1/diagrams/parse`) — `rest-endpoints.md:181-205, 415-432`
- **F-013:** Historical Local Git Sync (`POST /api/v1/sync/historical`) — `rest-endpoints.md:209-230`
- **F-014:** 120-Day Cloud Backfill & Job Polling (`POST /api/v1/sync/cloud`, `GET /api/v1/sync/status/{job_id}`) — `rest-endpoints.md:232-273`
- **F-015:** Temporal Knowledge Graph & Decision Lineage (`GET /api/v1/graph/lineage/{task_key}`) — `rest-endpoints.md:277-297`
- **F-016:** Real-Time Slack Alert Dispatch (`POST /api/v1/alerts/dispatch` / `/api/v1/alerts/slack`) — `rest-endpoints.md:301-325`, `CHANGELOG.md:75`
- **F-017:** Tenant Organizations & Continuity Map / SPOF (`POST/GET /api/v1/team/organizations*`, `GET /api/v1/team/continuity-map`) — `rest-endpoints.md:332-358`
- **F-018:** Active Anomaly Radar Feed & Handoff History (`GET /api/v1/team/anomalies-feed`, `GET /api/v1/team/handoff-history`) — `rest-endpoints.md:360-370`
- **F-019:** Tenant Integrations Management (Repos, Channels, Projects CRUD under `/api/v1/team/{org_id}/*`) — `rest-endpoints.md:372-380`
- **F-020:** Webhook Ingress (GitHub, Jira, Linear, GitLab, Slack) — `webhooks.md:12-18`
- **F-021:** Slack 3-Layer Noise Filter, Decision Extraction & Review Queue (`decision_review_queue`) — `IMPLEMENTATION_NOTES.md:45-70`, `CHANGELOG.md:38-40`
- **F-022:** Next.js Admin Web Portal (`apps/web`: landing, auth, register, onboarding, dashboard, download + `install.ps1`/`install.sh`) — `GOAL.md:72-74`, `CHANGELOG.md:57`
- **F-023:** Tauri 2.0 Desktop Floating HUD & Local `.git/HEAD` Watcher (`apps/desktop`) — `GOAL.md:76-78, 156-175`

## 7. Contradictions & Gaps Found in Docs
1. **Package Manager & Node Version Mismatch:** `AGENTS.md:3` mandates `pnpm install` (and forbids substituting), `README.md:5,132` specifies Node 20.x + `pnpm`, while `.github/workflows/ci.yml:75,82` uses `npm install`, `apps/web/Dockerfile:1,6` uses `node:18-alpine` and `npm install`, and `apps/web/` + `apps/desktop/` contain both `package-lock.json` and `pnpm-lock.yaml`.
2. **Migration Tooling Mismatch:** `AGENTS.md:3` specifies `alembic upgrade head` in `apps/api`, but `apps/api/requirements.txt` has no `alembic` and database migrations are raw SQL files in `db/migrations/001..006.sql` applied by `scripts/apply_supabase_migrations.py`.
3. **Duplicate / Conflicting `POST /api/v1/diagrams/parse` Spec:** `docs/03-api-and-contracts/rest-endpoints.md` defines it in Section 6 (lines 183-205) as JSON `{filename, content}` returning `200 OK` with components, AND in Section 12 (lines 417-432) as `multipart/form-data` (`file`, `organization_id`) returning `202 Accepted` with `task_id`.
4. **Alerts Endpoint Path Discrepancy:** `rest-endpoints.md:303` documents `POST /api/v1/alerts/dispatch`, whereas `CHANGELOG.md:75` documents `/api/v1/alerts/slack`.
5. **Web Portal Scope Contradiction:** `GOAL.md:19,73` states the web portal is ONLY for org registration, tool OAuth, and installer download (NO daily dev use), while `GOAL.md:148-152` adds ongoing manager visibility (Continuity Map, Anomaly Feed, Handoff History) to the Web Portal.
6. **CV Pipeline Tech Stack:** `README.md:45` and `GOAL.md:275` claim OpenCV + PaddleOCR (+ Docling), while `README.md:81` and `CHANGELOG.md:76` state PIL + OCR layout analysis heuristics.
7. **Broken Doc Links:** `docs/README.md:5` links to `ARCHITECTURE.md`, `SECURITY.md`, and `CONTRIBUTING.md:122` links to `SECURITY.md`, and `README.md:309` references `LICENSE` — none of `ARCHITECTURE.md`, `SECURITY.md`, `API.md`, or `LICENSE` exist in the repository root.
8. **Celery Queue Routing in `start.sh` / `workers/Dockerfile`:** `AGENTS.md:3` specifies `-Q ingest,embeddings,alerts,diagram`, whereas `apps/api/start.sh:13` and `workers/Dockerfile:20` omit `-Q ...` (using only default `celery` queue if tasks are routed to named queues).
9. **Hardcoded Personal Email in `render.yaml`:** `render.yaml:55` sets `SMTP_FROM_EMAIL` to `adityaeeshan5230@gmail.com`.
10. **Human Review Queue Web UI & Slack OAuth Missing by Design:** `IMPLEMENTATION_NOTES.md:78-85` explicitly notes that the `decision_review_queue` UI and multi-tenant Slack OAuth "Add to Slack" flow are not implemented yet.
