# Audit Ambiguities Log

| ID | Topic | Options / Discrepancy | Provisional Reading | Impact |
| :--- | :--- | :--- | :--- | :--- |
| **AMB-001** | `POST /api/v1/diagrams/parse` contract | `rest-endpoints.md` §6 (JSON -> 200) vs §12 (multipart -> 202). | Check actual implementation in `apps/api/app/api/v1/diagrams.py` during Phase 1/3. | Potential broken client or doc drift. |
| **AMB-002** | Alerts endpoint path | `rest-endpoints.md` (`/alerts/dispatch`) vs `CHANGELOG.md` (`/alerts/slack`). | Check `apps/api/app/api/v1/alerts.py` in Phase 1/3. | Doc drift or broken caller. |
| **AMB-003** | Node package manager | `AGENTS.md` mandates `pnpm`; `ci.yml` and `Dockerfile` use `npm`; both lockfiles exist. | Test with `pnpm` (or `npm` if `pnpm` unavailable) and report lockfile divergence as finding. | Reproducible build & CI/prod parity risk. |
| **AMB-004** | Local `.env` presence | `.env` exists in workspace root alongside `.env.example`. | Do NOT print `.env` secret values; inspect only variable names and whether it points to local or remote services before running any runtime command. | Safety: avoid touching production Supabase/Neo4j/Redis. |
