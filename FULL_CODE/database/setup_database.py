#!/usr/bin/env python3
"""Apply NOCAP CART SQL migrations to Supabase PostgreSQL idempotently.

Usage:
    python FULL_CODE/database/setup_database.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
MIGRATIONS_DIR = HERE / "migrations"


def load_env() -> str:
    for candidate in (
        HERE.parent / ".env",
        HERE.parent.parent / ".env",
        HERE.parent / "backend" / ".env",
    ):
        if candidate.exists():
            load_dotenv(candidate)
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        print(
            "ERROR: DATABASE_URL is not set. Copy FULL_CODE/.env.example to FULL_CODE/.env "
            "and configure your Supabase PostgreSQL connection string.",
            file=sys.stderr,
        )
        sys.exit(1)
    return db_url


def run_migrations(db_url: str) -> None:
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not migration_files:
        raise FileNotFoundError(f"No migration files found in {MIGRATIONS_DIR}")

    with psycopg.connect(db_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            conn.commit()

            cur.execute("SELECT version FROM schema_migrations;")
            applied = {row[0] for row in cur.fetchall()}

            for sql_file in migration_files:
                version = sql_file.name
                if version in applied:
                    print(f"[skip] {version} already applied")
                    continue
                sql = sql_file.read_text(encoding="utf-8")
                print(f"[apply] {version} ...")
                cur.execute(sql)
                cur.execute(
                    "INSERT INTO schema_migrations (version) VALUES (%s) ON CONFLICT (version) DO NOTHING;",
                    (version,),
                )
                conn.commit()
                print(f"[ok]    {version}")

            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name;
                """
            )
            tables = [r[0] for r in cur.fetchall()]
            print(f"Verified public tables ({len(tables)}): {', '.join(tables)}")


if __name__ == "__main__":
    url = load_env()
    run_migrations(url)
