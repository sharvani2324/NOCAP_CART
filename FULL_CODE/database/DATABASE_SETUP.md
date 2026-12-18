# NOCAP CART — Supabase PostgreSQL Setup Guide

## 1. Create Supabase Project
1. Sign in to [Supabase](https://supabase.com) and create a new project (recommended region: `ap-south-1` / Mumbai for low latency).
2. In **Project Settings -> API**, copy:
   - `Project URL` (`SUPABASE_URL`)
   - `anon / publishable key` (`SUPABASE_ANON_KEY`)
   - `service_role / secret key` (`SUPABASE_SERVICE_ROLE_KEY`)
3. In **Project Settings -> Database -> Connection string (URI)**, copy the PostgreSQL URI (`DATABASE_URL`). Replace `[YOUR-PASSWORD]` with your database password.
   - Note: For Render or IPv4-only environments, prefer the **Transaction Pooler** or **Session Pooler** URI (`port 6543` or `5432` on `pooler.supabase.com`) with `?sslmode=require`.

## 2. Configure Environment Variables
Copy `FULL_CODE/.env.example` to `FULL_CODE/.env` and fill in your credentials:
```ini
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_ANON_KEY=eyJ...
SUPABASE_SERVICE_ROLE_KEY=eyJ...
DATABASE_URL=postgresql://postgres.xxxx:PASSWORD@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require
```
Never commit `.env` to GitHub and never place `SUPABASE_SERVICE_ROLE_KEY` or `DATABASE_URL` inside `FULL_CODE/frontend/`.

## 3. Apply Database Migrations
Run the automated migration script (creates all 9 tables, constraints, GIN/B-tree indexes, and Row Level Security policies):
```bash
python FULL_CODE/database/setup_database.py
```

## 4. Import Official Catalogue (5,000 Products) & Policy (38 Records)
Run the automated idempotent importer:
```bash
python FULL_CODE/database/import_catalogue.py --data-dir R3_Grounded_Shopping_Assistant/data
```
Expected output:
- `Source catalogue validated: 5000 valid rows, 0 rejected rows.`
- `Source policy parsed: 38 section/subsection records.` (8 parent sections + 30 subsections)
- `Supabase products table count: 5000 (distinct product_id: 5000)`
- `Supabase policy_sections table count: 38`
