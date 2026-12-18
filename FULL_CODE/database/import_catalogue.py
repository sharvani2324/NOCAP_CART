#!/usr/bin/env python3
"""Repeatable, validated importer for the official R3 catalogue.csv and policy.md into Supabase PostgreSQL.

Usage:
    python FULL_CODE/database/import_catalogue.py [--data-dir path/to/data]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
VALID_STOCK = {"in_stock", "low_stock", "out_of_stock"}
PID_RE = re.compile(r"^SKU-[A-Z0-9]+$")


def resolve_data_dir(explicit: str | None) -> Path:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.getenv("NOCAP_DATA_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend(
        [
            REPO_ROOT / "R3_Grounded_Shopping_Assistant" / "data",
            REPO_ROOT / "data",
            HERE.parent / "data",
        ]
    )
    for c in candidates:
        if (c / "catalogue.csv").is_file() and (c / "policy.md").is_file():
            return c
    raise FileNotFoundError(
        "Could not locate official catalogue.csv and policy.md. Pass --data-dir or set NOCAP_DATA_DIR."
    )


def parse_policy_markdown(policy_path: Path) -> list[dict[str, Any]]:
    text = policy_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    records: list[dict[str, Any]] = []
    cur_sec_id: str | None = None
    cur_sec_name: str | None = None
    cur_sub_id: str | None = None
    cur_sub_name: str | None = None
    sec_buf: list[str] = []
    sub_buf: list[str] = []

    def flush_sub() -> None:
        nonlocal sub_buf
        if cur_sub_id is not None:
            content = "\n".join(sub_buf).strip()
            records.append(
                {
                    "section_id": cur_sub_id,
                    "parent_section_id": cur_sec_id,
                    "section_name": cur_sec_name or "",
                    "subsection_name": cur_sub_name,
                    "content": content,
                    "source_reference": "data/policy.md",
                }
            )
            sub_buf = []

    def flush_sec() -> None:
        nonlocal sec_buf
        if cur_sec_id is not None:
            content = "\n".join(sec_buf).strip()
            records.append(
                {
                    "section_id": cur_sec_id,
                    "parent_section_id": None,
                    "section_name": cur_sec_name or "",
                    "subsection_name": None,
                    "content": content,
                    "source_reference": "data/policy.md",
                }
            )
            sec_buf = []

    for line in lines:
        m_sec = re.match(r"^##\s+(\d+)\.\s+(.+?)\s*$", line)
        m_sub = re.match(r"^###\s+(\d+\.\d+)\s+(.+?)\s*$", line)
        if m_sec:
            flush_sub()
            flush_sec()
            cur_sec_id = m_sec.group(1)
            cur_sec_name = m_sec.group(2)
            cur_sub_id = None
            cur_sub_name = None
            sec_buf = [line]
        elif m_sub:
            flush_sub()
            cur_sub_id = m_sub.group(1)
            cur_sub_name = m_sub.group(2)
            sub_buf = []
            sec_buf.append(line)
        else:
            if cur_sec_id is not None:
                sec_buf.append(line)
            if cur_sub_id is not None:
                sub_buf.append(line)

    flush_sub()
    flush_sec()
    return records


def validate_and_load_catalogue(csv_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    required_cols = [
        "product_id",
        "title",
        "brand",
        "category",
        "sub_category",
        "description",
        "attributes",
        "price_inr",
        "mrp_inr",
        "stock_status",
        "rating",
        "review_count",
    ]
    valid_rows: list[dict[str, Any]] = []
    rejected: list[str] = []
    seen_ids: set[str] = set()

    with open(csv_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or any(col not in reader.fieldnames for col in required_cols):
            raise ValueError(f"Unexpected CSV schema. Got columns: {reader.fieldnames}")

        for idx, row in enumerate(reader, start=2):
            pid = (row.get("product_id") or "").strip()
            if not PID_RE.match(pid):
                rejected.append(f"row {idx}: invalid product_id {pid!r}")
                continue
            if pid in seen_ids:
                rejected.append(f"row {idx}: duplicate product_id {pid!r}")
                continue

            try:
                price_inr = int(row["price_inr"])
                mrp_inr = int(row["mrp_inr"])
                review_count = int(row["review_count"])
                if price_inr < 0 or mrp_inr < price_inr or review_count < 0:
                    raise ValueError("negative price/review or mrp < price")
                stock_status = (row.get("stock_status") or "").strip()
                if stock_status not in VALID_STOCK:
                    raise ValueError(f"invalid stock_status {stock_status!r}")
                raw_rating = (row.get("rating") or "").strip()
                rating = None if raw_rating == "" else round(float(raw_rating), 1)
                if rating is not None and not (1.0 <= rating <= 5.0):
                    raise ValueError(f"out-of-range rating {rating}")
                attrs = json.loads(row["attributes"]) if row.get("attributes") else {}
                if not isinstance(attrs, dict):
                    raise ValueError("attributes must be a JSON object")
            except Exception as exc:
                rejected.append(f"row {idx} ({pid}): {exc}")
                continue

            seen_ids.add(pid)
            valid_rows.append(
                {
                    "product_id": pid,
                    "title": row["title"].strip(),
                    "brand": row["brand"].strip(),
                    "category": row["category"].strip(),
                    "sub_category": row["sub_category"].strip(),
                    "description": row["description"].strip(),
                    "price_inr": price_inr,
                    "mrp_inr": mrp_inr,
                    "stock_status": stock_status,
                    "rating": rating,
                    "review_count": review_count,
                    "attributes_json": json.dumps(attrs, ensure_ascii=False),
                }
            )

    return valid_rows, rejected


def import_all(db_url: str, data_dir: Path) -> None:
    cat_path = data_dir / "catalogue.csv"
    policy_path = data_dir / "policy.md"

    products, rejected = validate_and_load_catalogue(cat_path)
    policy_records = parse_policy_markdown(policy_path)

    print(f"Source catalogue validated: {len(products)} valid rows, {len(rejected)} rejected rows.")
    if rejected:
        for msg in rejected[:10]:
            print(f"  REJECTED: {msg}", file=sys.stderr)

    print(f"Source policy parsed: {len(policy_records)} section/subsection records.")

    upsert_product_sql = """
    INSERT INTO products (
        product_id, title, brand, category, sub_category, description,
        price_inr, mrp_inr, stock_status, rating, review_count, attributes, retailer_url
    ) VALUES (
        %(product_id)s, %(title)s, %(brand)s, %(category)s, %(sub_category)s, %(description)s,
        %(price_inr)s, %(mrp_inr)s, %(stock_status)s, %(rating)s, %(review_count)s,
        %(attributes_json)s::jsonb, NULL
    )
    ON CONFLICT (product_id) DO UPDATE SET
        title = EXCLUDED.title,
        brand = EXCLUDED.brand,
        category = EXCLUDED.category,
        sub_category = EXCLUDED.sub_category,
        description = EXCLUDED.description,
        price_inr = EXCLUDED.price_inr,
        mrp_inr = EXCLUDED.mrp_inr,
        stock_status = EXCLUDED.stock_status,
        rating = EXCLUDED.rating,
        review_count = EXCLUDED.review_count,
        attributes = EXCLUDED.attributes,
        updated_at = NOW();
    """

    upsert_policy_sql = """
    INSERT INTO policy_sections (
        section_id, parent_section_id, section_name, subsection_name, content, source_reference
    ) VALUES (
        %(section_id)s, %(parent_section_id)s, %(section_name)s, %(subsection_name)s,
        %(content)s, %(source_reference)s
    )
    ON CONFLICT (section_id) DO UPDATE SET
        parent_section_id = EXCLUDED.parent_section_id,
        section_name = EXCLUDED.section_name,
        subsection_name = EXCLUDED.subsection_name,
        content = EXCLUDED.content,
        source_reference = EXCLUDED.source_reference,
        updated_at = NOW();
    """

    with psycopg.connect(db_url, autocommit=False) as conn:
        with conn.cursor() as cur:
            batch_size = 500
            for start in range(0, len(products), batch_size):
                batch = products[start : start + batch_size]
                cur.executemany(upsert_product_sql, batch)
            cur.executemany(upsert_policy_sql, policy_records)
            conn.commit()

            cur.execute("SELECT COUNT(*), COUNT(DISTINCT product_id) FROM products;")
            db_count, distinct_count = cur.fetchone()
            cur.execute("SELECT COUNT(*) FROM policy_sections;")
            pol_count = cur.fetchone()[0]

    print(f"Supabase products table count: {db_count} (distinct product_id: {distinct_count})")
    print(f"Supabase policy_sections table count: {pol_count}")

    if db_count != len(products) or distinct_count != len(products):
        raise RuntimeError(
            f"Integrity check failed: DB has {db_count} rows / {distinct_count} unique IDs vs {len(products)} source rows."
        )
    print("Catalogue and policy import verified successfully.")


def main() -> int:
    for candidate in (
        HERE.parent / ".env",
        HERE.parent.parent / ".env",
        HERE.parent / "backend" / ".env",
    ):
        if candidate.exists():
            load_dotenv(candidate)

    ap = argparse.ArgumentParser(description="Import official R3 catalogue & policy into Supabase PostgreSQL")
    ap.add_argument("--data-dir", default=None, help="Path to official R3 data/ directory")
    args = ap.parse_args()

    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        print("ERROR: DATABASE_URL is not set in environment or .env.", file=sys.stderr)
        return 1

    data_dir = resolve_data_dir(args.data_dir)
    import_all(db_url, data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
