import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.rag import retriever  # noqa: E402


def test_choose_model_requests_clarification_for_missing_or_conflicting_model():
    assert retriever.choose_model("How do I check overheating?", None)[0] is None
    model, message = retriever.choose_model("Why is TX-450 overheating?", "TX-550")
    assert model is None
    assert "TX-450" in message
    assert "TX-550" in message


def test_missing_model_asks_before_loading_embedding_model(monkeypatch):
    def fail_if_loaded(_model_name):
        raise AssertionError("model should not load until model selection is clear")

    monkeypatch.setattr(retriever, "load_embedding_model", fail_if_loaded)
    service = retriever.ManualRetriever(store=object())

    result = service.search("How do I check overheating?")

    assert result["status"] == "needs_clarification"


def test_search_returns_cited_results_for_selected_model(monkeypatch):
    class Vector(list):
        def tolist(self):
            return list(self)

    class FakeEncoder:
        def encode(self, text, normalize_embeddings):
            return Vector([1.0, 0.0])

    class FakeStore:
        def search(self, embedding, equipment_model, top_k):
            assert equipment_model == "TX-450"
            return [
                {
                    "text": "Inspect the cooling fan.",
                    "distance": 0.2,
                    "metadata": {"manual_name": "TX450.pdf", "page_number": 42},
                }
            ]

    monkeypatch.setattr(retriever, "load_embedding_model", lambda model_name: FakeEncoder())
    service = retriever.ManualRetriever(store=FakeStore())

    result = service.search("Why is TX-450 overheating?")

    assert result["status"] == "found"
    assert result["results"][0]["source"]["page_number"] == 42

