"""Bridge to run the UNMODIFIED official R3 evaluate.py script and store results."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from app.core.config import Settings
from app.evaluation.submission_generator import generate_predictions_file
from app.services.assistant_service import AssistantService


def run_official_dev_evaluation(
    settings: Settings,
    assistant: AssistantService,
    repository: Any,
    model_mode: str = "deterministic_hybrid_retrieval",
) -> Dict[str, Any]:
    eval_script = settings.resolve_evaluator_path()
    data_dir = settings.resolve_data_dir()
    if not eval_script or not data_dir:
        raise FileNotFoundError(
            "Official evaluate.py and data/ directory are required locally to execute a live evaluation run."
        )

    dev_q = data_dir / "questions_dev.csv"
    dev_truth = data_dir / "questions_dev_truth.jsonl"
    if not dev_q.is_file() or not dev_truth.is_file():
        raise FileNotFoundError("Missing questions_dev.csv or questions_dev_truth.jsonl in data_dir.")

    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        pred_path = tmp / "R3_dev_predictions.jsonl"
        out_score = tmp / "dev_score.json"

        preds = generate_predictions_file(assistant, dev_q, pred_path)
        pred_by_qid = {p["question_id"]: p for p in preds}
        q_texts = dict(
            pd.read_csv(dev_q, dtype=str)[["question_id", "question_text"]].itertuples(index=False, name=None)
        )

        cmd = [
            sys.executable,
            str(eval_script),
            "--submission",
            str(pred_path),
            "--truth",
            str(dev_truth),
            "--data-dir",
            str(data_dir),
            "--out",
            str(out_score),
            "--details",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Official evaluate.py failed (exit {proc.returncode}): {proc.stderr or proc.stdout}")

        report = json.loads(out_score.read_text(encoding="utf-8"))
        details_path = tmp / "score_details.jsonl"
        details: List[Dict[str, Any]] = []
        if details_path.is_file():
            for line in details_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                d = json.loads(line)
                qid = d["question_id"]
                p = pred_by_qid.get(qid, {})
                d["question_text"] = q_texts.get(qid, "")
                d["latency_ms"] = p.get("latency_ms", 0.0)
                d["prediction"] = p
                details.append(d)

    repository.save_evaluation_run(run_id=run_id, model_mode=model_mode, report=report, details=details)
    return {"run_id": run_id, "report": report, "details": details}
