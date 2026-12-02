# KAIRO: Local Development & Multi-Service Runbook

> **Domain:** DevOps & Infrastructure  
> **Document ID:** KAIRO-OPS-DEV  
> **Target:** Local Developer Environment, Docker Compose & Tunneling

---

## 1. Prerequisites

* **Python:** `3.11` / `3.12` with [`uv`](https://github.com/astral-sh/uv)
* **Node.js:** `20.x LTS` with [`pnpm`](https://pnpm.io/)
* **Docker & Docker Compose**
* **Tunneling Tool:** `ngrok` or `cloudflared`

---

## 2. Fast Local Execution

```bash
# 1. Start Docker multi-container environment
docker-compose up --build -d

# 2. Start local tunnel for external webhooks
ngrok http 8000
# Output: https://xyz.ngrok-free.app

# 3. Configure webhook URL in Jira / GitHub / Slack
# https://xyz.ngrok-free.app/api/v1/webhooks/{provider}
```

---

## 3. Direct Local Execution (Without Docker)

Run all Python commands from the repository root so `apps.*`, `workers.*`, and `packages.*` resolve cleanly:

```bash
# 1. Install backend & frontend dependencies
pip install -r apps/api/requirements.txt
cd apps/web && pnpm install && cd ../..

# 2. Apply Supabase Postgres & Neo4j migrations (with .env configured)
python scripts/apply_supabase_migrations.py
python graph/migrate.py --up

# 3. Start Backend API Gateway, Celery Worker, and Next.js Portal
uvicorn apps.api.app.main:app --host 0.0.0.0 --port 8000 --reload
celery -A workers.celery_app worker --loglevel=info -Q ingest,embeddings,alerts,diagram --concurrency=4
cd apps/web && pnpm dev
```
