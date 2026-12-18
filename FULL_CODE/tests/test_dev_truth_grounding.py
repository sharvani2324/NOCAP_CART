"""Complete 40-question questions_dev_truth.jsonl + Semantic Paraphrase Verification Suite."""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # type: ignore[import-not-found]
from app.database.repository import LocalMemoryRepository  # type: ignore[import-not-found]
from app.evaluation.evaluator_bridge import run_official_dev_evaluation  # type: ignore[import-not-found]
from app.retrieval.catalogue_loader import CatalogueIndex  # type: ignore[import-not-found]
from app.retrieval.policy_loader import PolicyIndex  # type: ignore[import-not-found]
from app.services.assistant_service import AssistantService  # type: ignore[import-not-found]


def test_all_40_dev_truth_questions_and_semantic_equivalents() -> None:
    settings = get_settings()
    data_dir = settings.resolve_data_dir()
    assert data_dir is not None
    cat = CatalogueIndex.from_csv(data_dir / "catalogue.csv")
    pol = PolicyIndex.from_markdown(data_dir / "policy.md")
    repo = LocalMemoryRepository()
    asst = AssistantService(cat, pol, repo)

    # 1. Verify all 40 questions_dev_truth.jsonl records via official R3 evaluate.py
    eval_res = run_official_dev_evaluation(settings, asst, repo)
    report = eval_res["report"]
    assert report["n_truth_questions"] == 40
    assert report["n_missing_predictions"] == 0
    assert report["components"]["hallucinated_prices_total"] == 0
    assert report["components"]["action_accuracy"] == 1.0
    assert report["components"]["grounded_rate_all_answered"] == 1.0
    assert report["primary_score"] == 1.0

    for d in eval_res["details"]:
        assert d["score"] == 1.0, f"{d['question_id']} failed: {d}"
        assert d["issues"] == [], f"{d['question_id']} had issues: {d['issues']}"

    # 2. Cross-check every truth record's required_facts & policy_sections against actual catalogue / policy.md
    truth_rows = [
        json.loads(line)
        for line in (data_dir / "questions_dev_truth.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(truth_rows) == 40
    for row in truth_rows:
        for pid in row["acceptable_product_ids"] + row["clarify_candidate_ids"]:
            assert pid in cat.by_id, f"Missing truth SKU {pid}"
        for rf in row["required_facts"]:
            prod = cat.by_id[rf["product_id"]]
            actual = prod.get(rf["field"], (prod.get("attributes") or {}).get(rf["field"]))
            assert actual == rf["value"], f"Discrepancy on {rf}"
        for sec_spec in row["policy_sections"]:
            for sec_id in sec_spec.split("|"):
                assert sec_id in pol.valid_section_ids, f"Missing policy section {sec_id}"

    # 3. Verify semantic / English / Hindi Devanagari / Hinglish paraphrases
    paraphrases = [
        ("Is Sanchayo NimbusMax steel container set available?", "clarify", ["SKU-MWGEAUCR", "SKU-SEU9NIIX"], []),
        ("संचाया निम्बसमैक्स स्टील कंटेनर सेट स्टॉक में है?", "clarify", ["SKU-MWGEAUCR", "SKU-SEU9NIIX"], []),
        ("सबसे सस्ती किंग साइज कॉटन बेडशीट जो स्टॉक में हो", "answer", ["SKU-IXMRJ2KH"], []),
        ("इयरबड्स की सील खोल दी, रिटर्न हो जाएगा?", "answer", [], ["6.2"]),
        ("Which is cheaper between Wavefin RippleLoop purple and teal earbuds?", "answer", ["SKU-BRYRE060", "SKU-ONJO0PC7"], []),
        ("जीएसटी अलग से लगेगा क्या?", "answer", [], ["7.1"]),
        ("My mixer stopped working, how do I claim warranty?", "answer", [], ["3.4"]),
        ("Show me silver payal / anklets", "refuse", [], []),
    ]
    for q, exp_act, exp_pids, exp_pols in paraphrases:
        res = asst.process_turn(q, persist=False)
        assert res.action == exp_act, f"{q!r}: got {res.action}"
        if exp_pids:
            assert set(exp_pids) <= set(res.cited_product_ids) or bool(set(exp_pids) & set(res.cited_product_ids))
        for sec in exp_pols:
            assert sec in res.cited_policy_sections, f"{q!r}: missing {sec} in {res.cited_policy_sections}"
