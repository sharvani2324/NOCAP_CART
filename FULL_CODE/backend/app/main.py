"""NOCAP CART FastAPI Application Entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import chat, compare, conversations, evaluation, health, policies, products, voice
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.connection import DatabaseManager
from app.database.repository import LocalMemoryRepository, PostgresRepository
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.policy_loader import PolicyIndex
from app.services.assistant_service import AssistantService
from app.services.llm_adapter import LocalModelAdapter
from app.services.policy_digest import verify_digest
from app.services.voice_stt import get_voice_stt_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = configure_logging()
    settings = get_settings()
    app.state.settings = settings

    db_manager = DatabaseManager(settings)
    app.state.db_manager = db_manager

    catalogue: CatalogueIndex | None = None
    policy: PolicyIndex | None = None
    repo = None

    if db_manager.connected:
        db_health = db_manager.check_health()
        tables = set(db_health.get("tables") or [])
        has_catalogue_tables = {"products", "policy_sections"}.issubset(tables)
        has_conversation_tables = {"conversations", "messages"}.issubset(tables)
        pg_repo = PostgresRepository(db_manager)

        if has_catalogue_tables:
            db_products = pg_repo.load_all_products()
            db_policies = pg_repo.load_all_policies()
            if db_products and db_policies:
                catalogue = CatalogueIndex.from_db_rows(db_products)
                policy = PolicyIndex.from_db_rows(db_policies)
                logger.info(
                    "Loaded %d products and %d policy records from Supabase PostgreSQL.",
                    len(catalogue.products),
                    len(policy.records),
                )
            else:
                logger.warning("Supabase PostgreSQL tables exist but are empty; checking local official data fallback.")
        else:
            logger.warning(
                "Supabase PostgreSQL connected, but public tables (products, policy_sections) do not exist yet; "
                "using verified local R3 data fallback."
            )

        if has_conversation_tables:
            repo = pg_repo

    if catalogue is None or policy is None:
        if not settings.allow_local_catalogue_fallback:
            raise RuntimeError(
                "Supabase PostgreSQL is unavailable or empty and ALLOW_LOCAL_CATALOGUE_FALLBACK is false."
            )
        data_dir = settings.resolve_data_dir()
        if data_dir is None:
            raise RuntimeError(
                "Could not locate official R3 data directory (catalogue.csv & policy.md) and Supabase is not populated."
            )
        catalogue = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
        policy = PolicyIndex.from_markdown(data_dir / "policy.md")
        if repo is None:
            repo = LocalMemoryRepository()
        logger.info(
            "Loaded %d products and %d policy records from official data dir %s (DB mode: %s).",
            len(catalogue.products),
            len(policy.records),
            data_dir,
            "supabase_postgresql" if db_manager.connected else "local_dev_fallback",
        )

    model_adapter = LocalModelAdapter(settings)

    # Safety net: the concise policy digest must stay consistent with the official policy text.
    digest_problems = verify_digest(policy.subsections)
    if digest_problems:
        logger.warning("Policy digest mismatch with official policy: %s", "; ".join(digest_problems))
    assistant = AssistantService(catalogue=catalogue, policy=policy, repository=repo, model_adapter=model_adapter)

    app.state.catalogue = catalogue
    app.state.policy = policy
    app.state.repository = repo
    app.state.model_adapter = model_adapter
    app.state.assistant = assistant

    voice_stt = get_voice_stt_service()
    voice_stt.bind_catalogue(catalogue)
    if voice_stt.is_model_cached():
        warmed = voice_stt.warm_up()
        logger.info("Voice STT bound to catalogue (%d brands); model warmed=%s.", len(catalogue.brands), warmed)
    app.state.voice_stt = voice_stt

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="NOCAP CART API",
        description="Grounded Conversational Shopping Assistant — No Cap. Just Verified Shopping.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"^https://([a-z0-9-]+\.onrender\.com|[a-z0-9-]+\.netlify\.app)$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(products.router)
    app.include_router(chat.router)
    app.include_router(compare.router)
    app.include_router(policies.router)
    app.include_router(conversations.router)
    app.include_router(evaluation.router)
    app.include_router(voice.router)

    return app


app = create_app()
