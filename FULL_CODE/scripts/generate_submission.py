#!/usr/bin/env python3
"""Generate official submission/R3_predictions.jsonl and run dev evaluation check."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

FULL_CODE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = FULL_CODE_DIR.parent
BACKEND_DIR = FULL_CODE_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.repository import LocalMemoryRepository
from app.evaluation.evaluator_bridge import run_official_dev_evaluation
from app.evaluation.submission_generator import generate_predictions_file
from app.retrieval.catalogue_loader import CatalogueIndex
from app.retrieval.policy_loader import PolicyIndex
from app.services.assistant_service import AssistantService


def main() -> int:
    settings = get_settings()
    data_dir = settings.resolve_data_dir()
    eval_script = settings.resolve_evaluator_path()
    if not data_dir:
        print("ERROR: Official data/ folder not found.", file=sys.stderr)
        return 1

    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    repo = LocalMemoryRepository()
    assistant = AssistantService(cat, pol, repo)

    # 1. Official dev evaluation check
    dev_res = run_official_dev_evaluation(settings, assistant, repo)
    rep = dev_res["report"]
    print(f"DEV PRIMARY SCORE: {rep['primary_score']:.4f} | Hallucinated prices: {rep['components']['hallucinated_prices_total']}")

    # 2. Generate submission/R3_predictions.jsonl
    out_path = REPO_ROOT / "submission" / "R3_predictions.jsonl"
    preds = generate_predictions_file(assistant, data_dir / "questions_test.csv", out_path)
    print(f"Wrote {len(preds)} test predictions to {out_path}")

    # 3. Validate format via official evaluate.py (validate_submission)
    if eval_script:
        sys.path.insert(0, str(eval_script.parent))
        import evaluate as official_eval  # type: ignore

        rows = official_eval.load_jsonl(out_path, "submission")
        validated = official_eval.validate_submission(rows)
        print(f"Official evaluate.py validate_submission PASSED ({len(validated)} unique question_ids).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
