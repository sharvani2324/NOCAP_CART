"""Optional Local Offline Model Adapter (strictly respects R3 MODELS.md & Section 8)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.core.config import FULL_CODE_DIR, REPO_ROOT, Settings


def _discover_local_model_paths() -> tuple[Path | None, Path | None]:
    """Locate optional downloaded GGUF LLM and MiniLM embedding directories if present."""
    search_roots = [
        REPO_ROOT / "R3_Grounded_Shopping_Assistant" / "models",
        REPO_ROOT / "models",
        FULL_CODE_DIR / "models",
    ]
    llm_candidate: Path | None = None
    emb_candidate: Path | None = None

    for root in search_roots:
        if not root.is_dir():
            continue
        if llm_candidate is None:
            ggufs = sorted(root.rglob("*.gguf"))
            if ggufs:
                llm_candidate = ggufs[0]
        if emb_candidate is None:
            for sub_name in ("all-MiniLM-L6-v2", "sentence-transformers_all-MiniLM-L6-v2"):
                candidate = root / sub_name
                if candidate.is_dir() and (candidate / "config.json").is_file():
                    emb_candidate = candidate
                    break
    return llm_candidate, emb_candidate


class LocalModelAdapter:
    """Manages optional offline GGUF / embedding models without ever inventing facts."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.llm = None
        self.embedder = None
        self.mode_label = "deterministic_hybrid_retrieval"
        self.llm_active = False
        self.embedding_active = False
        self.last_error: Optional[str] = None
        discovered_llm, discovered_emb = _discover_local_model_paths()
        self.optional_models_detected = bool(discovered_llm or discovered_emb)
        self._discovered_llm = discovered_llm
        self._discovered_emb = discovered_emb
        self._try_load()

    def _try_load(self) -> None:
        if not self.settings.enable_local_models:
            return

        errors: list[str] = []
        llm_target = self.settings.llm_model_path.strip()
        llm_path = Path(llm_target) if llm_target else self._discovered_llm

        if llm_path is not None:
            if llm_path.is_file():
                try:
                    from llama_cpp import Llama  # type: ignore

                    self.llm = Llama(model_path=str(llm_path), n_ctx=2048, verbose=False)
                    self.llm_active = True
                    self.mode_label = "hybrid_retrieval_plus_local_qwen_gguf"
                except ImportError:
                    self.llm = None
                    self.llm_active = False
                    errors.append("Optional package llama-cpp-python is not installed.")
                except Exception:
                    self.llm = None
                    self.llm_active = False
                    errors.append("Local LLM runtime could not be initialized.")
            else:
                errors.append("Configured LLM model file was not found.")

        emb_target = self.settings.embedding_model_path.strip()
        emb_path = Path(emb_target) if emb_target else self._discovered_emb

        if emb_path is not None:
            if emb_path.exists():
                try:
                    from sentence_transformers import SentenceTransformer  # type: ignore

                    self.embedder = SentenceTransformer(str(emb_path))
                    self.embedding_active = True
                except ImportError:
                    self.embedder = None
                    self.embedding_active = False
                    errors.append("Optional package sentence-transformers is not installed.")
                except Exception:
                    self.embedder = None
                    self.embedding_active = False
                    errors.append("Local embedding model could not be initialized.")
            else:
                errors.append("Configured embedding model directory was not found.")

        if llm_path is None and emb_path is None:
            errors.append(
                "Local model mode is enabled, but no downloaded GGUF or embedding model files were found."
            )

        self.last_error = " ".join(errors) if errors else None

    def status_summary(
        self,
        pipeline_ok: bool = True,
        pipeline_error: Optional[str] = None,
        pipeline_details: Optional[dict] = None,
    ) -> dict:
        if self.llm_active:
            optional_llm_status = "Loaded (Local GGUF)"
        elif self.settings.enable_local_models and (self.settings.llm_model_path.strip() or self._discovered_llm):
            optional_llm_status = "Unavailable"
        elif self._discovered_llm:
            optional_llm_status = "On Disk (Disabled)"
        else:
            optional_llm_status = "Not Installed"

        if self.embedding_active:
            optional_embedding_status = "Loaded (MiniLM)"
        elif self.settings.enable_local_models and (self.settings.embedding_model_path.strip() or self._discovered_emb):
            optional_embedding_status = "Unavailable"
        elif self._discovered_emb:
            optional_embedding_status = "On Disk (Disabled)"
        else:
            optional_embedding_status = "Not Installed"

        if not pipeline_ok:
            status = "Unavailable"
            provider = "Deterministic Grounding Engine"
            reason = pipeline_error or "Deterministic query-processing pipeline failed live verification."
        elif self.llm_active or self.embedding_active:
            status = "Operational"
            provider = "Deterministic Grounding Engine + Local Offline Model"
            reason = "Local offline model runtime and deterministic catalogue/policy grounding passed live verification."
        else:
            status = "Operational"
            provider = "Deterministic Grounding Engine"
            if self.settings.enable_local_models and self.last_error:
                reason = (
                    f"Primary Deterministic Grounding Engine is operational (TF-IDF, RapidFuzz, attribute & policy grounding). "
                    f"Optional local model runtime note: {self.last_error}"
                )
            else:
                reason = (
                    "Primary Deterministic Grounding Engine (TF-IDF, RapidFuzz, attribute verification & policy grounding) "
                    "passed live query-pipeline checks. Optional offline LLM and embedding models are not installed and are not required."
                )

        return {
            "status": status,
            "provider": provider,
            "runtime_mode": "Catalogue and Policy Grounding",
            "reason": reason,
            "mode": self.mode_label,
            "enable_local_models": self.settings.enable_local_models,
            "optional_models_detected": self.optional_models_detected,
            "optional_llm_status": optional_llm_status,
            "optional_embedding_status": optional_embedding_status,
            "llm_active": self.llm_active,
            "embedding_active": self.embedding_active,
            "pipeline_verified": pipeline_ok,
            "pipeline_details": pipeline_details or {},
            "retrieval_engine": "Hybrid TF-IDF + RapidFuzz + Attribute & Policy Grounding",
        }
