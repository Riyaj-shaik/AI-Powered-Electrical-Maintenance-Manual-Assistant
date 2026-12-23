import sys
from pathlib import Path

from fastapi.testclient import TestClient

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.api.main import create_app  # noqa: E402


class FakeRetriever:
    def search(self, question, equipment_model=None, top_k=5):
        if not equipment_model:
            return {"status": "needs_clarification", "message": "Which model?", "results": []}
        return {
            "status": "found",
            "equipment_model": equipment_model,
            "results": [{"text": "Inspect the fan.", "source": {"manual_name": "manual.pdf", "page_number": 4}}],
        }


class FakeAnswerProvider:
    def answer(self, question, retrieval):
        return {
            "answer": "Inspect the fan.",
            "sources": [retrieval["results"][0]["source"]],
            "confidence": "supported",
            "needs_engineer_verification": True,
        }


def test_api_returns_clarification_without_calling_answer_provider():
    client = TestClient(create_app(FakeRetriever(), FakeAnswerProvider()))

    response = client.post("/query", json={"question": "What should I inspect?"})

    assert response.status_code == 200
    assert response.json()["status"] == "needs_clarification"
    assert response.json()["answer"] is None


def test_api_returns_grounded_answer_and_latency():
    client = TestClient(create_app(FakeRetriever(), FakeAnswerProvider()))

    response = client.post(
        "/query",
        json={"question": "What should I inspect?", "equipment_model": "TX-450", "generate_answer": True},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["answer"]["sources"][0]["page_number"] == 4
    assert body["answer"]["needs_engineer_verification"] is True
    assert body["latency_ms"] >= 0


def test_health_does_not_require_model_or_api_key_initialization():
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["retrieval_initialized"] is False
