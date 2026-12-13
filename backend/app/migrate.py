import os
from pathlib import Path

import psycopg

from .config import settings


def apply():
    if settings.database_url.startswith("sqlite:"):
        return
    root = Path(os.environ.get("MIGRATION_DIR", Path(__file__).resolve().parents[2] / "database" / "migrations"))
    migrations = sorted(root.glob("*.sql"))
    if not migrations:
        raise RuntimeError("No database migrations found")
    url = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url, connect_timeout=10, gssencmode="disable") as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(7863219)")
            cursor.execute("CREATE TABLE IF NOT EXISTS public.jebitrade_schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
            cursor.execute("ALTER TABLE public.jebitrade_schema_migrations ENABLE ROW LEVEL SECURITY")
            for migration in migrations:
                cursor.execute("SELECT 1 FROM public.jebitrade_schema_migrations WHERE name = %s", (migration.name,))
                if not cursor.fetchone():
                    cursor.execute(migration.read_text(encoding="utf-8"))
                    cursor.execute("INSERT INTO public.jebitrade_schema_migrations(name) VALUES (%s)", (migration.name,))


if __name__ == "__main__":
    apply()
