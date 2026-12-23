import json
import sys
from pathlib import Path

import pytest

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.llm.groq_provider import (  # noqa: E402
    GroqAnswerProvider,
    GroqNotConfiguredError,
)


class FakeGroq:
    def __init__(self, content):
        self.content = content
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        assert kwargs["response_format"]["type"] == "json_schema"
        return type(
            "Response",
            (),
            {"choices": [type("Choice", (), {"message": type("Message", (), {"content": self.content})()})()]},
        )()


def test_answer_only_returns_sources_from_retrieved_context():
    provider = GroqAnswerProvider(
        api_key="test-key",
        client=FakeGroq(
            json.dumps(
                {
                    "answer": "Inspect the fan.",
                    "supporting_source_ids": ["S1", "not-a-source"],
                    "insufficient_evidence": False,
                }
            )
        ),
    )
    retrieval = {
        "status": "found",
        "equipment_model": "TX-450",
        "results": [{"text": "Inspect fan", "source": {"manual_name": "TX450.pdf", "page_number": 42}}],
    }

    result = provider.answer("What should I inspect?", retrieval)

    assert result["confidence"] == "supported"
    assert result["sources"] == [{"manual_name": "TX450.pdf", "page_number": 42}]
    assert result["needs_engineer_verification"] is True


def test_missing_key_is_only_required_for_hosted_generation():
    provider = GroqAnswerProvider(api_key="", client=None)
    no_evidence = {"status": "no_evidence", "message": "No matching pages.", "results": []}

    assert provider.answer("Question", no_evidence)["confidence"] == "insufficient"
    with pytest.raises(GroqNotConfiguredError):
        provider.answer(
            "Question",
            {"status": "found", "results": [{"text": "text", "source": {}}]},
        )
