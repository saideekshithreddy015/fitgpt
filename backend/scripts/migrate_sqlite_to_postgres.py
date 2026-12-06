"""One-time, non-destructive SQLite -> PostgreSQL data migration.

Run from backend/ after setting:
  SOURCE_DATABASE_URL=sqlite:///./fitgpt.db
  DATABASE_URL=<Neon connection string>
  CONFIRM_MIGRATION=YES

The script refuses to run unless the source contains every application table and
the destination application tables are empty. It preserves primary keys and
verifies row counts before reporting success. It never deletes or modifies source data.
"""
import json
import os
import sys

from sqlalchemy import create_engine, inspect, select, func, text
from sqlalchemy.engine import make_url

from app.database import Base, normalize_database_url
from app import models  # noqa: F401 - registers all mapped tables


def main() -> int:
    source_url = os.getenv("SOURCE_DATABASE_URL", "").strip()
    target_url = os.getenv("DATABASE_URL", "").strip()
    if not source_url or not target_url:
        raise SystemExit("Set SOURCE_DATABASE_URL and DATABASE_URL before running.")
    if os.getenv("CONFIRM_MIGRATION") != "YES":
        raise SystemExit("Set CONFIRM_MIGRATION=YES after taking a separate source backup.")

    source = create_engine(source_url, pool_pre_ping=True)
    target = create_engine(normalize_database_url(target_url), pool_pre_ping=True)
    try:
        source_tables = set(inspect(source).get_table_names())
        required = {table.name for table in Base.metadata.sorted_tables}
        missing = sorted(required - source_tables)
        if missing:
            raise SystemExit("Source database is missing application tables: " + ", ".join(missing))

        Base.metadata.create_all(target)
        with target.connect() as connection:
            existing = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in Base.metadata.sorted_tables
            }
        nonempty = {name: count for name, count in existing.items() if count}
        if nonempty:
            raise SystemExit("Destination is not empty; refusing to append or overwrite: " + json.dumps(nonempty))

        copied = {}
        with source.connect() as source_conn, target.begin() as target_conn:
            for table in Base.metadata.sorted_tables:
                count = 0
                result = source_conn.execute(select(table).order_by(*([table.c.id] if "id" in table.c else [])))
                while True:
                    batch = [dict(row) for row in result.mappings().fetchmany(500)]
                    if not batch:
                        break
                    target_conn.execute(table.insert(), batch)
                    count += len(batch)
                copied[table.name] = count

            if target.dialect.name == "postgresql":
                for table in Base.metadata.sorted_tables:
                    if "id" in table.c:
                        target_conn.execute(text(
                            "SELECT setval(pg_get_serial_sequence(:table_name, 'id'), "
                            "GREATEST(COALESCE((SELECT MAX(id) FROM " + table.name + "), 1), 1), "
                            "EXISTS (SELECT 1 FROM " + table.name + "))"
                        ), {"table_name": table.name})

        with target.connect() as connection:
            verified = {
                table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
                for table in Base.metadata.sorted_tables
            }
        if copied != verified:
            raise RuntimeError("Post-migration row-count verification failed: copied="
                + json.dumps(copied) + " verified=" + json.dumps(verified))
        print(json.dumps({"status": "verified", "copied_rows": copied, "verified_rows": verified}, indent=2))
        return 0
    finally:
        source.dispose()
        target.dispose()


if __name__ == "__main__":
    sys.exit(main())
