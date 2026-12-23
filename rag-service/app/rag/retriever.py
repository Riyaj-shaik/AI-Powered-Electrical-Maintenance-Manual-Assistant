"""Retrieve page-cited chunks from the matching equipment model's manuals."""

from __future__ import annotations

import re
from typing import Any

from app.vectorstore.chroma_store import ManualVectorStore


DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_DISTANCE_THRESHOLD = 0.9
MODEL_PATTERN = re.compile(r"\b[A-Z][A-Z0-9]{1,7}[- ]?\d{2,5}[A-Z0-9-]*\b", re.IGNORECASE)


def load_embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name, device="cpu")


def model_mentions(question: str) -> list[str]:
    return list(dict.fromkeys(match.upper().replace(" ", "-") for match in MODEL_PATTERN.findall(question)))


def normalize_model(value: str) -> str:
    return re.sub(r"[-\s]", "", value).casefold()


def choose_model(question: str, equipment_model: str | None) -> tuple[str | None, str | None]:
    """Return a clear model or a clarification message; never guess on conflict."""
    mentioned = model_mentions(question)
    selected = equipment_model.strip() if equipment_model else ""
    if len(mentioned) > 1:
        return None, f"I found multiple equipment models ({', '.join(mentioned)}). Which model should I use?"
    if selected:
        if mentioned and normalize_model(mentioned[0]) != normalize_model(selected):
            return None, f"The question mentions {mentioned[0]}, but the selected model is {selected}. Which should I use?"
        return selected, None
    if len(mentioned) == 1:
        return mentioned[0], None
    return None, "Which equipment model is this question about?"


class ManualRetriever:
    def __init__(
        self,
        store: ManualVectorStore | None = None,
        embedding_model: str = DEFAULT_EMBEDDING_MODEL,
        distance_threshold: float = DEFAULT_DISTANCE_THRESHOLD,
    ):
        if not 0 <= distance_threshold <= 2:
            raise ValueError("distance_threshold must be between 0 and 2")
        self.store = store or ManualVectorStore()
        self._model = None
        self.embedding_model = embedding_model
        self.distance_threshold = distance_threshold

    @property
    def model(self):
        if self._model is None:
            self._model = load_embedding_model(self.embedding_model)
        return self._model

    def search(
        self,
        question: str,
        equipment_model: str | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("question must not be empty")
        if top_k < 1:
            raise ValueError("top_k must be positive")
        model_name, clarification = choose_model(question, equipment_model)
        if clarification:
            return {"status": "needs_clarification", "message": clarification, "results": []}

        query_vector = self.model.encode(question, normalize_embeddings=True).tolist()
        matches = self.store.search(query_vector, model_name, top_k)
        matches = [match for match in matches if match["distance"] <= self.distance_threshold]
        if not matches:
            return {
                "status": "no_evidence",
                "equipment_model": model_name,
                "message": "No sufficiently close matching manual pages were found. No repair steps can be supported.",
                "results": [],
            }

        results = []
        for match in matches:
            metadata = match["metadata"]
            results.append(
                {
                    "text": match["text"],
                    "distance": match["distance"],
                    "source": {
                        "manual_id": metadata.get("manual_id"),
                        "manual_name": metadata.get("manual_name"),
                        "equipment_model": metadata.get("equipment_model"),
                        "page_number": metadata.get("page_number"),
                        "section_heading": metadata.get("section_heading"),
                        "source_type": metadata.get("source_type"),
                        "ocr_confidence": metadata.get("ocr_confidence"),
                    },
                }
            )
        return {"status": "found", "equipment_model": model_name, "results": results}
