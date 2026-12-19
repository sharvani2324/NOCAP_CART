"""NOCAP CART backend configuration and official path resolution."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

APP_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = APP_DIR.parent
FULL_CODE_DIR = BACKEND_DIR.parent
REPO_ROOT = FULL_CODE_DIR.parent

for env_file in (BACKEND_DIR / ".env", FULL_CODE_DIR / ".env", REPO_ROOT / ".env"):
    if env_file.exists():
        load_dotenv(env_file, override=False)


class Settings(BaseSettings):
    app_name: str = Field(default="NOCAP CART")
    environment: str = Field(default="development")
    port: int = Field(default=8000)

    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    supabase_service_role_key: str = Field(default="")
    database_url: str = Field(default="")

    frontend_url: str = Field(default="http://localhost:5173")
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    allow_local_catalogue_fallback: bool = Field(default=True)
    nocap_data_dir: str = Field(default="")
    dataset_b64: str = Field(default="")
    dataset_b64_path: str = Field(default="")

    enable_local_models: bool = Field(default=False)
    embedding_model_path: str = Field(default="")
    llm_model_path: str = Field(default="")

    model_config = {"extra": "ignore"}

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        for extra in (self.frontend_url, "https://cheery-babka-85ff0f.netlify.app"):
            if extra:
                clean = extra.strip().rstrip("/")
                if clean and clean not in origins:
                    origins.append(clean)
        return origins or ["http://localhost:5173"]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.database_url.strip())

    def resolve_data_dir(self) -> Path | None:
        candidates = []
        if self.nocap_data_dir.strip():
            candidates.append(Path(self.nocap_data_dir.strip()))
        candidates.extend(
            [
                REPO_ROOT / "R3_Grounded_Shopping_Assistant" / "data",
                REPO_ROOT / "data",
                FULL_CODE_DIR / "data",
                BACKEND_DIR / "data",
            ]
        )
        for path in candidates:
            if (path / "catalogue.csv").is_file() and (path / "policy.md").is_file():
                return path

        from app.retrieval.catalogue_loader import extract_dataset_b64_to_dir

        b64_candidates = []
        if self.dataset_b64.strip():
            b64_candidates.append(self.dataset_b64.strip())
        if self.dataset_b64_path.strip():
            b64_candidates.append(Path(self.dataset_b64_path.strip()))
        b64_candidates.extend(
            [
                REPO_ROOT / "dataset.b64",
                FULL_CODE_DIR / "dataset.b64",
                BACKEND_DIR / "dataset.b64",
            ]
        )
        for src in b64_candidates:
            if isinstance(src, Path) and not src.is_file():
                continue
            try:
                return extract_dataset_b64_to_dir(src)
            except Exception:
                continue
        return None

    def resolve_evaluator_path(self) -> Path | None:
        candidates = [
            REPO_ROOT / "R3_Grounded_Shopping_Assistant" / "evaluate.py",
            REPO_ROOT / "evaluate.py",
            FULL_CODE_DIR / "evaluate.py",
        ]
        for path in candidates:
            if path.is_file():
                return path
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
