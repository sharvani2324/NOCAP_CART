"""Health & System Status routes."""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Request

router = APIRouter(tags=["system"])


def _safe_catalogue_source(state) -> str:
    raw = (getattr(state.catalogue, "source_name", "") or "").lower()
    if raw.startswith("supabase"):
        return "Supabase PostgreSQL"
    return "Verified Local Catalogue"


def _build_retrieval_diagnostics(state) -> dict:
    catalogue_ok = False
    catalogue_error: str | None = None
    products_count = 0
    categories_count = 0
    try:
        cat = getattr(state, "catalogue", None)
        if cat and len(cat.products) > 0:
            products_count = len(cat.products)
            categories_count = len(cat.categories)
            scores = cat.hybrid_scores("laptop")
            if len(scores) == products_count:
                catalogue_ok = True
            else:
                catalogue_error = "Catalogue search index size mismatch."
        else:
            catalogue_error = "Catalogue index is empty or not loaded."
    except Exception:
        catalogue_error = "Catalogue retrieval check failed."

    policy_ok = False
    policy_error: str | None = None
    subsections_count = 0
    policy_source: str | None = None
    try:
        pol = getattr(state, "policy", None)
        if pol and len(pol.subsections) > 0:
            subsections_count = len(pol.subsections)
            policy_source = getattr(pol, "source_name", None)
            policy_ok = True
        else:
            policy_error = "Policy sections are empty or not loaded."
    except Exception:
        policy_error = "Policy retrieval check failed."

    return {
        "catalogue": {
            "status": "Operational" if catalogue_ok else "Unavailable",
            "products_count": products_count,
            "categories_count": categories_count,
            "source": _safe_catalogue_source(state) if catalogue_ok else "Unavailable",
            "error": catalogue_error,
        },
        "policy": {
            "status": "Operational" if policy_ok else "Unavailable",
            "available": policy_ok,
            "subsections_count": subsections_count,
            "source": policy_source or "Unavailable",
            "error": policy_error,
        },
    }


def _probe_ai_runtime(state) -> dict:
    """Exercise the live deterministic query-processing pipeline before reporting Operational."""
    pipeline_ok = False
    pipeline_error: str | None = None
    details: dict = {
        "tfidf_ready": False,
        "rapidfuzz_ready": False,
        "catalogue_probe_hits": 0,
        "policy_probe_sections": 0,
    }
    try:
        import rapidfuzz  # noqa: F401
        details["rapidfuzz_ready"] = True

        cat = getattr(state, "catalogue", None)
        assistant = getattr(state, "assistant", None)
        if not cat or not assistant:
            pipeline_error = "Assistant pipeline is not initialized."
        else:
            scores = cat.hybrid_scores("cotton kurta")
            details["tfidf_ready"] = len(scores) == len(cat.products) and len(cat.products) > 0
            parsed = assistant.parser.parse("cotton kurta under 1500")
            hits, _ = assistant.search_engine.search_and_rank(parsed)
            details["catalogue_probe_hits"] = len(hits)
            pol_res = assistant.policy_service.answer_policy("return policy")
            cited = pol_res.cited_policy_sections or []
            details["policy_probe_sections"] = len(cited)

            if details["tfidf_ready"] and len(hits) > 0 and pol_res.action == "answer" and len(cited) > 0:
                pipeline_ok = True
            else:
                pipeline_error = "Deterministic retrieval probe returned incomplete product or policy evidence."
    except Exception:
        pipeline_error = "Query-processing pipeline probe failed during health verification."

    return state.model_adapter.status_summary(
        pipeline_ok=pipeline_ok,
        pipeline_error=pipeline_error,
        pipeline_details=details,
    )


def _build_env_checklist(settings, db_health: dict) -> list[dict]:
    """Validate configuration non-destructively without ever exposing secrets."""
    items: list[dict] = []

    supa_url = settings.supabase_url.strip()
    if not supa_url:
        items.append({"key": "SUPABASE_URL", "label": "Supabase URL", "status": "Missing", "detail": "Project REST URL is not set."})
    elif supa_url.startswith("https://") and ".supabase." in supa_url:
        items.append({"key": "SUPABASE_URL", "label": "Supabase URL", "status": "Configured", "detail": "Valid HTTPS Supabase project endpoint."})
    else:
        items.append({"key": "SUPABASE_URL", "label": "Supabase URL", "status": "Invalid", "detail": "Expected https://<project-ref>.supabase.co URL."})

    anon_key = settings.supabase_anon_key.strip()
    if not anon_key:
        items.append({"key": "SUPABASE_ANON_KEY", "label": "Publishable Key", "status": "Missing", "detail": "Supabase anon/publishable key is not set."})
    elif len(anon_key) >= 20:
        items.append({"key": "SUPABASE_ANON_KEY", "label": "Publishable Key", "status": "Configured", "detail": "Present for backend Supabase REST checks."})
    else:
        items.append({"key": "SUPABASE_ANON_KEY", "label": "Publishable Key", "status": "Invalid", "detail": "Configured key appears malformed or too short."})

    svc_key = settings.supabase_service_role_key.strip()
    if not svc_key:
        items.append({"key": "SUPABASE_SERVICE_ROLE_KEY", "label": "Secret Key", "status": "Missing", "detail": "Backend service role key is not set."})
    elif len(svc_key) >= 20:
        items.append({"key": "SUPABASE_SERVICE_ROLE_KEY", "label": "Secret Key", "status": "Configured", "detail": "Loaded backend-only; never exposed to browser."})
    else:
        items.append({"key": "SUPABASE_SERVICE_ROLE_KEY", "label": "Secret Key", "status": "Invalid", "detail": "Configured secret key appears malformed or too short."})

    db_url = settings.database_url.strip()
    if not db_url:
        items.append({"key": "DATABASE_URL", "label": "Database URI", "status": "Missing", "detail": "Set DATABASE_URL to your Supabase Session Pooler URI."})
    else:
        try:
            u = urlparse(db_url)
            valid_scheme = u.scheme in ("postgresql", "postgres")
            valid_parts = bool(u.hostname and u.username and u.password)
        except Exception:
            valid_scheme = False
            valid_parts = False
            u = None

        if not valid_scheme or not valid_parts:
            items.append({"key": "DATABASE_URL", "label": "Database URI", "status": "Invalid", "detail": "Malformed PostgreSQL URI (expected postgresql://user:password@host:port/postgres)."})
        elif not db_health.get("supabase_connected"):
            items.append({"key": "DATABASE_URL", "label": "Database URI", "status": "Invalid", "detail": db_health.get("error") or "PostgreSQL connection check failed."})
        else:
            mode = db_health.get("connection_mode") or "PostgreSQL"
            items.append({"key": "DATABASE_URL", "label": "Database URI", "status": "Configured", "detail": f"Verified via {mode} with SSL active."})

    if not settings.enable_local_models:
        items.append({
            "key": "ENABLE_LOCAL_MODELS",
            "label": "Optional Local LLM",
            "status": "Not required",
            "detail": "Disabled; Deterministic Grounding Engine handles retrieval and verification.",
        })
    else:
        items.append({
            "key": "ENABLE_LOCAL_MODELS",
            "label": "Optional Local LLM",
            "status": "Configured",
            "detail": "Local offline model adapter enabled.",
        })

    return items


@router.get("/health")
def health_check(request: Request) -> dict:
    state = request.app.state
    db_health = state.db_manager.check_health() if state.db_manager else {
        "status": "Disconnected",
        "supabase_configured": False,
        "supabase_connected": False,
        "supabase_api_reachable": False,
        "database_backend": "local_dev_fallback",
        "error": "Database manager not initialized.",
    }
    retrieval = _build_retrieval_diagnostics(state)
    models = _probe_ai_runtime(state)
    return {
        "status": "ok",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "app": state.settings.app_name,
        "environment": state.settings.environment,
        "catalogue_loaded": retrieval["catalogue"]["products_count"],
        "catalogue_source": retrieval["catalogue"]["source"],
        "policy_sections_loaded": retrieval["policy"]["subsections_count"],
        "database": db_health,
        "retrieval": retrieval,
        "models": models,
    }


@router.get("/api/settings")
def get_public_settings(request: Request) -> dict:
    """Expose strictly non-secret configuration and real integration status."""
    state = request.app.state
    s = state.settings
    db_health = state.db_manager.check_health() if state.db_manager else {}
    retrieval = _build_retrieval_diagnostics(state)
    models = _probe_ai_runtime(state)
    return {
        "app_name": s.app_name,
        "environment": s.environment,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "backend_status": "Connected",
        "supabase_url_configured": bool(s.supabase_url.strip()),
        "supabase_anon_key_configured": bool(s.supabase_anon_key.strip()),
        "supabase_service_key_configured": bool(s.supabase_service_role_key.strip()),
        "database_url_configured": bool(s.database_url.strip()),
        "env_checklist": _build_env_checklist(s, db_health),
        "database_status": db_health,
        "retrieval": retrieval,
        "catalogue_source": retrieval["catalogue"]["source"],
        "catalogue_count": retrieval["catalogue"]["products_count"],
        "policy_subsections_count": retrieval["policy"]["subsections_count"],
        "models": models,
    }
