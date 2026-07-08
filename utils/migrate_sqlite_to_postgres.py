import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import MetaData, Table, create_engine, select, text, inspect
from sqlalchemy.engine import Engine

# Allow direct execution: python utils/migrate_sqlite_to_postgres.py
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.db import Base


def _chunked_rows(conn, table: Table, batch_size: int = 1000):
    stmt = select(table)
    result = conn.execute(stmt)
    while True:
        rows = result.fetchmany(batch_size)
        if not rows:
            break
        yield [dict(r._mapping) for r in rows]


def _disable_pg_fk_checks(conn):
    conn.execute(text("SET session_replication_role = replica;"))


def _enable_pg_fk_checks(conn):
    conn.execute(text("SET session_replication_role = DEFAULT;"))


def _truncate_target(conn, metadata: MetaData):
    names = [t.name for t in metadata.sorted_tables]
    if not names:
        return
    quoted = ", ".join(f'"{n}"' for n in names)
    conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))


def _target_has_data(conn, metadata: MetaData) -> bool:
    for table in metadata.sorted_tables:
        n = conn.execute(text(f'SELECT COUNT(1) FROM "{table.name}"')).scalar() or 0
        if int(n) > 0:
            return True
    return False


def _copy_table_data(src: Engine, dst: Engine, table: Table):
    with src.connect() as src_conn, dst.begin() as dst_conn:
        total = 0
        for rows in _chunked_rows(src_conn, table):
            if not rows:
                continue
            dst_conn.execute(table.insert(), rows)
            total += len(rows)
        return total


def migrate(sqlite_url: str, postgres_url: str, wipe_target: bool = True):
    src_engine = create_engine(sqlite_url)
    dst_engine = create_engine(postgres_url)

    # Ensure destination schema exists.
    Base.metadata.create_all(bind=dst_engine)

    src_md = MetaData()
    src_md.reflect(bind=src_engine)
    dst_md = MetaData()
    dst_md.reflect(bind=dst_engine)

    src_tables = {t.name: t for t in src_md.tables.values()}
    dst_tables = {t.name: t for t in Base.metadata.sorted_tables}
    common = [name for name in src_tables if name in dst_tables]

    if not common:
        src_names = inspect(src_engine).get_table_names()
        dst_names = inspect(dst_engine).get_table_names()
        raise RuntimeError(
            "No common tables found between source and destination. "
            f"Source tables: {len(src_names)}; Destination tables: {len(dst_names)}. "
            "Check SQLITE_URL points to your real existing DB file."
        )

    with dst_engine.begin() as conn:
        _disable_pg_fk_checks(conn)
        try:
            if not wipe_target and _target_has_data(conn, dst_md):
                raise RuntimeError(
                    "Target PostgreSQL already has data. "
                    "Set WIPE_TARGET=1 to replace it, or start with an empty database."
                )
            if wipe_target:
                _truncate_target(conn, dst_md)
        finally:
            _enable_pg_fk_checks(conn)

    copied = {}
    with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
        _disable_pg_fk_checks(dst_conn)
        try:
            for name in common:
                table = dst_tables[name]
                total = 0
                for rows in _chunked_rows(src_conn, src_tables[name]):
                    if not rows:
                        continue
                    dst_conn.execute(table.insert(), rows)
                    total += len(rows)
                copied[name] = total
        finally:
            _enable_pg_fk_checks(dst_conn)

    # Keep sequences aligned when explicit IDs were inserted.
    with dst_engine.begin() as conn:
        _disable_pg_fk_checks(conn)
        try:
            for name, table in dst_tables.items():
                if "id" not in table.c:
                    continue
                conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('\"{name}\"','id'), "
                        f"COALESCE((SELECT MAX(id) FROM \"{name}\"), 1), true)"
                    )
                )
        finally:
            _enable_pg_fk_checks(conn)

    print("Migration complete.")
    for name in sorted(copied.keys()):
        print(f"- {name}: {copied[name]} rows")


if __name__ == "__main__":
    sqlite_url = os.getenv("SQLITE_URL")
    if not sqlite_url:
        biztrack = Path("biztrack.db")
        zenith = Path("zenith.db")
        if biztrack.exists() and biztrack.stat().st_size > 0:
            sqlite_url = "sqlite:///biztrack.db"
        elif zenith.exists() and zenith.stat().st_size > 0:
            sqlite_url = "sqlite:///zenith.db"
        elif biztrack.exists():
            sqlite_url = "sqlite:///biztrack.db"
        elif zenith.exists():
            sqlite_url = "sqlite:///zenith.db"
        else:
            raise SystemExit(
                "No local SQLite DB found. Set SQLITE_URL explicitly, e.g. "
                "SQLITE_URL=sqlite:////absolute/path/to/biztrack.db"
            )
    postgres_url = os.getenv("POSTGRES_URL") or os.getenv("DATABASE_URL")
    wipe_target = (os.getenv("WIPE_TARGET", "0").strip() != "0")

    if not postgres_url:
        raise SystemExit(
            "Set POSTGRES_URL (or DATABASE_URL) first, e.g. "
            "'postgresql+psycopg://user:pass@localhost:5432/biztrack'"
        )
    if not postgres_url.startswith("postgresql"):
        raise SystemExit("POSTGRES_URL must be a PostgreSQL SQLAlchemy URL.")

    migrate(sqlite_url=sqlite_url, postgres_url=postgres_url, wipe_target=wipe_target)
