import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.vectorstore.chroma_store import ManualVectorStore  # noqa: E402


def test_upsert_is_idempotent_and_search_filters_by_model(tmp_path):
    store = ManualVectorStore(tmp_path / "chroma")
    base = {
        "chunk_id": "doc:42:0",
        "text": "Inspect the cooling fan before returning the transformer to service.",
        "embedding": [1.0, 0.0, 0.0],
        "manual_name": "TX450.pdf",
        "page_number": 42,
        "equipment_model": "TX-450",
    }
    store.upsert([base])
    store.upsert([{**base, "text": "Updated text for the same source chunk."}])
    store.upsert(
        [
            {
                **base,
                "chunk_id": "other:42:0",
                "manual_name": "TX550.pdf",
                "equipment_model": "TX-550",
            }
        ]
    )

    matches = store.search([1.0, 0.0, 0.0], "TX-450", top_k=3)

    assert len(matches) == 1
    assert matches[0]["chunk_id"] == "doc:42:0"
    assert matches[0]["text"] == "Updated text for the same source chunk."
    assert matches[0]["metadata"]["page_number"] == 42
