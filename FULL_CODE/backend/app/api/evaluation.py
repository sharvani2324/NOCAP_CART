"""Official Evaluation & Submission Generator API routes."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.core.config import REPO_ROOT
from app.evaluation.evaluator_bridge import run_official_dev_evaluation
from app.evaluation.submission_generator import generate_predictions_file

router = APIRouter(prefix="/api", tags=["evaluation"])


@router.get("/evaluation")
def list_evaluations(request: Request) -> dict:
    repo = request.app.state.repository
    runs = repo.list_evaluation_runs(limit=20)
    latest_detail = repo.get_evaluation_run_detail(runs[0]["run_id"]) if runs else None
    return {"runs": runs, "latest_detail": latest_detail}


@router.get("/evaluation/{run_id}")
def get_evaluation_detail(run_id: str, request: Request) -> dict:
    repo = request.app.state.repository
    detail = repo.get_evaluation_run_detail(run_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Evaluation run {run_id} not found.")
    return detail


@router.post("/evaluation/run")
def run_evaluation(request: Request) -> dict:
    state = request.app.state
    try:
        result = run_official_dev_evaluation(
            settings=state.settings,
            assistant=state.assistant,
            repository=state.repository,
            model_mode=state.model_adapter.mode_label,
        )
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {exc}")


@router.post("/submission/generate")
def generate_submission(request: Request) -> dict:
    state = request.app.state
    data_dir = state.settings.resolve_data_dir()
    if not data_dir or not (data_dir / "questions_test.csv").is_file():
        raise HTTPException(
            status_code=400,
            detail="Official data/questions_test.csv not found locally to generate submission/R3_predictions.jsonl.",
        )
    out_path = REPO_ROOT / "submission" / "R3_predictions.jsonl"
    preds = generate_predictions_file(state.assistant, data_dir / "questions_test.csv", out_path)
    return {
        "status": "generated",
        "output_path": str(out_path),
        "count": len(preds),
    }
