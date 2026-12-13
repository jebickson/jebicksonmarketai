"""Render the initial PostgreSQL migration from the current SQLAlchemy schema."""
from pathlib import Path
import sys

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.models import Base

database = root / "database" / "migrations"
database.mkdir(parents=True, exist_ok=True)
dialect = postgresql.dialect()
parts = ["-- Initial JebiTrade schema. Apply through app.migrate."]
for table in Base.metadata.sorted_tables:
    parts.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
    for index in sorted(table.indexes, key=lambda item: item.name):
        parts.append(str(CreateIndex(index).compile(dialect=dialect)) + ";")
for table in Base.metadata.sorted_tables:
    parts.append(f"ALTER TABLE public.{table.name} ENABLE ROW LEVEL SECURITY;")
parts.append("""-- The API is the write path. Deny PostgREST access even when default grants are present.
DO $$
DECLARE
  role_name text;
  names text := 'profiles,user_settings,assets,market_quotes,historical_prices,portfolios,holdings,orders,trades,transactions,watchlists,watchlist_items,price_alerts,notifications,news_bookmarks,backtest_results,ai_predictions,audit_logs,jebitrade_schema_migrations';
  table_name text;
BEGIN
  FOREACH table_name IN ARRAY string_to_array(names, ',') LOOP
    IF to_regclass(format('public.%I', table_name)) IS NOT NULL THEN
      EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC', table_name);
      FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
          EXECUTE format('REVOKE ALL ON public.%I FROM %I', table_name, role_name);
        END IF;
      END LOOP;
    END IF;
  END LOOP;
END $$;
""")
(database / "202612130001_initial.sql").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
