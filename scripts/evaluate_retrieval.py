"""Measure the 40-question manual retrieval set without inventing missing metrics."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rag-service"))

from app.rag.retriever import ManualRetriever  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=ROOT / "data/evaluation/questions.json")
    parser.add_argument("--ground-truth", type=Path, default=ROOT / "data/evaluation/ground_truth.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/evaluation/results.json")
    parser.add_argument("--include-llm", action="store_true", help="Also make hosted Groq calls for answer latency")
    args = parser.parse_args()

    questions = json.loads(args.questions.read_text(encoding="utf-8"))
    ground_truth = {row["question_id"]: row for row in json.loads(args.ground_truth.read_text(encoding="utf-8"))}
    retriever = ManualRetriever()
    answer_provider = None
    if args.include_llm:
        from app.llm.groq_provider import GroqAnswerProvider

        answer_provider = GroqAnswerProvider()

    reciprocal_ranks, retrieval_ms, answer_ms = [], [], []
    top1_correct = model_filter_correct = hits_at_3 = 0
    for item in questions:
        expected = ground_truth[item["question_id"]]
        start = time.perf_counter()
        response = retriever.search(item["question"], item["equipment_model"], top_k=3)
        retrieval_ms.append((time.perf_counter() - start) * 1000)
        results = response["results"]
        model_filter_correct += int(all(result["source"]["equipment_model"] == item["equipment_model"] for result in results))
        rank = next(
            (
                index
                for index, result in enumerate(results, start=1)
                if result["source"].get("manual_name") == expected["expected_manual"]
                and result["source"].get("page_number") == expected["page_number"]
            ),
            None,
        )
        hits_at_3 += int(rank is not None)
        reciprocal_ranks.append(1 / rank if rank else 0)
        top1_correct += int(rank == 1)
        if answer_provider:
            answer_provider.answer(item["question"], response)
            answer_ms.append((time.perf_counter() - start) * 1000)

    count = len(questions)
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "question_count": count,
        "manual_count": len({item["expected_manual"] for item in questions}),
        "recall_at_3": hits_at_3 / count if count else None,
        "mrr": statistics.mean(reciprocal_ranks) if reciprocal_ranks else None,
        "source_accuracy_at_1": top1_correct / count if count else None,
        "equipment_model_filter_accuracy": model_filter_correct / count if count else None,
        "mean_retrieval_latency_ms": statistics.mean(retrieval_ms) if retrieval_ms else None,
        "mean_end_to_end_latency_ms": statistics.mean(answer_ms) if answer_ms else None,
        "end_to_end_latency_measured": bool(answer_provider),
        "groundedness": "Requires human review; no automated score is claimed.",
        "targets": {"recall_at_3": 0.9, "end_to_end_latency_ms_below": 10000},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
