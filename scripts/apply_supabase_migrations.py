import sys
from pathlib import Path

import psycopg2

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from apps.api.app.core.config import get_settings

settings = get_settings()
if not settings.DATABASE_URL or "localhost" in settings.DATABASE_URL and len(sys.argv) < 2:
    print("Using configured DATABASE_URL from settings.")

sql_path = sys.argv[1] if len(sys.argv) > 1 else "db/migrations/001_initial_schema.sql"

print(f"Reading {sql_path}...")
with open(sql_path, encoding="utf-8") as f:
    sql_script = f.read()

print("Connecting to PostgreSQL via DATABASE_URL...")
conn = psycopg2.connect(settings.DATABASE_URL, connect_timeout=15)
conn.autocommit = True
cur = conn.cursor()

print(f"Applying {sql_path} on PostgreSQL...")
cur.execute(sql_script)
print("Migration applied successfully!")

cur.execute("""
    SELECT table_name
    FROM information_schema.tables
    WHERE table_schema = 'public'
    ORDER BY table_name;
""")
tables = [r[0] for r in cur.fetchall()]
print("Successfully verified tables:")
for t in tables:
    print(f" - public.{t}")

conn.close()
