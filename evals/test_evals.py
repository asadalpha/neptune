from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_BACKEND_DIR = _REPO_ROOT / "backend"
for _p in (str(_REPO_ROOT), str(_BACKEND_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evals.run_evals import FAITHFULNESS_THRESHOLD, P99_LATENCY_BUDGET_MS, run_evaluation  # noqa: E402


def test_agentic_rag_beats_quality_gates() -> None:
    summary = run_evaluation(write_artifact=True)

    agentic = summary["agentic_rag"]
    assert agentic["faithfulness"] >= FAITHFULNESS_THRESHOLD, (
        f"Faithfulness {agentic['faithfulness']} fell below {FAITHFULNESS_THRESHOLD}"
    )
    assert agentic["recall_at_5"] >= 0.85
    assert agentic["refusal_accuracy"] >= 0.90
    assert agentic["p99_ttft_ms"] <= P99_LATENCY_BUDGET_MS, (
        f"p99 latency {agentic['p99_ttft_ms']}ms exceeded {P99_LATENCY_BUDGET_MS}ms budget"
    )
    assert len(summary["strategies"]) == 4
    assert summary["ci_gate_passed"] is True
