"""Supabase PostgreSQL connection manager & health verification."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator, Optional
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings

logger = logging.getLogger("nocap_cart.db")


class DatabaseManager:
    """Manages connections to Supabase PostgreSQL via DATABASE_URL."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.database_url = settings.database_url.strip()
        self.last_error: Optional[str] = None
        self.connected: bool = False
        if self.database_url:
            self.check_health()

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is not configured.")
        kwargs: dict = {"row_factory": dict_row, "connect_timeout": 5}
        low_url = self.database_url.lower()
        if "sslmode=" not in low_url and ("supabase.co" in low_url or "supabase.com" in low_url):
            kwargs["sslmode"] = "require"
        if "pooler.supabase.com" in low_url or ":6543/" in low_url:
            kwargs["prepare_threshold"] = None
        conn = psycopg.connect(self.database_url, **kwargs)
        try:
            yield conn
        finally:
            conn.close()

    def _sanitize_error(self, exc: Exception) -> str:
        """Convert low-level socket/driver errors into actionable, secret-free diagnostics."""
        raw = str(exc).lower()
        hostname = ""
        try:
            hostname = (urlparse(self.database_url).hostname or "").lower()
        except Exception:
            hostname = ""

        if "getaddrinfo failed" in raw or "failed to resolve host" in raw or "name or service not known" in raw:
            if hostname.startswith("db.") and hostname.endswith(".supabase.co"):
                return (
                    "PostgreSQL hostname could not be resolved on this network. "
                    "Supabase direct database hosts are IPv6-only; update DATABASE_URL to the "
                    "IPv4-compatible Session Pooler URI from Supabase Dashboard -> Connect."
                )
            return "PostgreSQL hostname could not be resolved. Check the DATABASE_URL host and network DNS settings."
        if "timed out" in raw or "timeout" in raw or "connection refused" in raw:
            return "PostgreSQL connection timed out or was refused. Verify database host, port, and firewall access."
        if "authentication failed" in raw or "password" in raw:
            return "PostgreSQL authentication failed. Verify the database username and password in DATABASE_URL."
        if "ssl" in raw or "certificate" in raw:
            return "PostgreSQL SSL connection failed. Verify sslmode=require is enabled."
        return "PostgreSQL connection is currently unavailable. Check DATABASE_URL configuration and network access."

    def _check_supabase_rest_api(self) -> tuple[bool, Optional[str]]:
        supabase_url = self.settings.supabase_url.strip().rstrip("/")
        if not supabase_url:
            return False, "SUPABASE_URL is not configured."
        api_key = (
            self.settings.supabase_service_role_key.strip()
            or self.settings.supabase_anon_key.strip()
        )
        headers: dict[str, str] = {}
        if api_key:
            headers["apikey"] = api_key
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            resp = httpx.get(f"{supabase_url}/rest/v1/", headers=headers, timeout=3.0)
            if resp.status_code < 400:
                return True, None
            if resp.status_code in (401, 403):
                return False, f"Supabase REST API rejected credentials (HTTP {resp.status_code})."
            return False, f"Supabase REST API returned HTTP {resp.status_code}."
        except Exception:
            return False, "Supabase REST API is unreachable from this host."

    def _connection_mode(self) -> tuple[str, bool]:
        if not self.database_url:
            return "Unconfigured", False
        low = self.database_url.lower()
        try:
            host = (urlparse(self.database_url).hostname or "").lower()
        except Exception:
            host = ""
        if "pooler.supabase.com" in host:
            mode = "Session Pooler (IPv4)" if ":5432" in low or urlparse(self.database_url).port == 5432 else "Transaction Pooler (IPv4)"
        elif host.startswith("db.") and host.endswith(".supabase.co"):
            mode = "Direct Host (IPv6-only)"
        else:
            mode = "Custom PostgreSQL URI"
        ssl_enabled = (
            "sslmode=require" in low
            or "sslmode=verify" in low
            or ("supabase.co" in low or "supabase.com" in low) and "sslmode=disable" not in low
        )
        return mode, ssl_enabled

    def check_health(self) -> dict:
        api_reachable, api_note = self._check_supabase_rest_api()
        conn_mode, ssl_enabled = self._connection_mode()
        if not self.database_url:
            self.connected = False
            self.last_error = "DATABASE_URL is not configured."
            return {
                "status": "Disconnected",
                "supabase_configured": False,
                "supabase_connected": False,
                "supabase_api_reachable": api_reachable,
                "supabase_api_note": api_note,
                "database_backend": "local_dev_fallback" if self.settings.allow_local_catalogue_fallback else "unconfigured",
                "connection_mode": conn_mode,
                "ssl_active": False,
                "schema_ready": False,
                "conversations_ready": False,
                "tables": [],
                "products_count": 0,
                "policy_sections_count": 0,
                "schema_note": None,
                "error": self.last_error,
            }
        try:
            with self.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 AS ok;")
                    cur.fetchone()
                    cur.execute(
                        """
                        SELECT table_name FROM information_schema.tables
                        WHERE table_schema = 'public' ORDER BY table_name;
                        """
                    )
                    tables = [r["table_name"] for r in cur.fetchall()]
                    prod_count = 0
                    pol_count = 0
                    if "products" in tables:
                        cur.execute("SELECT COUNT(*) AS c FROM products;")
                        prod_count = int(cur.fetchone()["c"])
                    if "policy_sections" in tables:
                        cur.execute("SELECT COUNT(*) AS c FROM policy_sections;")
                        pol_count = int(cur.fetchone()["c"])
            self.connected = True
            self.last_error = None
            schema_ready = "products" in tables and "policy_sections" in tables and prod_count > 0 and pol_count > 0
            conversations_ready = "conversations" in tables and "messages" in tables
            schema_note = None
            if not ("products" in tables and "policy_sections" in tables):
                schema_note = (
                    "PostgreSQL connection and authentication succeeded, but NOCAP tables (products, policy_sections) "
                    "are not present in public schema yet; retrieval is served from the verified local R3 files."
                )
            elif not schema_ready:
                schema_note = (
                    "PostgreSQL tables exist, but products or policy_sections currently contain 0 rows; "
                    "retrieval is falling back to the verified local R3 files."
                )
            return {
                "status": "Connected",
                "supabase_configured": True,
                "supabase_connected": True,
                "supabase_api_reachable": api_reachable,
                "supabase_api_note": api_note,
                "database_backend": "supabase_postgresql" if schema_ready else "supabase_postgresql_uninitialized",
                "connection_mode": conn_mode,
                "ssl_active": ssl_enabled,
                "schema_ready": schema_ready,
                "conversations_ready": conversations_ready,
                "tables": tables,
                "products_count": prod_count,
                "policy_sections_count": pol_count,
                "schema_note": schema_note,
                "error": None,
            }
        except Exception as exc:
            self.connected = False
            self.last_error = self._sanitize_error(exc)
            logger.warning("Supabase PostgreSQL health check failed: %s", self.last_error)
            return {
                "status": "Disconnected",
                "supabase_configured": True,
                "supabase_connected": False,
                "supabase_api_reachable": api_reachable,
                "supabase_api_note": api_note,
                "database_backend": "local_dev_fallback" if self.settings.allow_local_catalogue_fallback else "disconnected",
                "connection_mode": conn_mode,
                "ssl_active": False,
                "schema_ready": False,
                "conversations_ready": False,
                "tables": [],
                "products_count": 0,
                "policy_sections_count": 0,
                "schema_note": None,
                "error": self.last_error,
            }
