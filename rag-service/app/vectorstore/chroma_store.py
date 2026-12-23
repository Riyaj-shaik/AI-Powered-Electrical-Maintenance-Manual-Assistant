"""Small Chroma wrapper for storing and searching precomputed local vectors."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import chromadb


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "rag-service" / "chroma_db"
DEFAULT_COLLECTION = "manual_chunks"
DEFAULT_EMBEDDED_FILE = PROJECT_ROOT / "data" / "processed" / "embedded_chunks.jsonl"
UPSERT_BATCH_SIZE = 128


def clean_metadata(chunk: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Chroma metadata supports scalar values, so omit nulls and vectors."""
    excluded = {"text", "embedding"}
    return {
        key: value
        for key, value in chunk.items()
        if key not in excluded and isinstance(value, (str, int, float, bool))
    }


class ManualVectorStore:
    def __init__(self, path: Path = DEFAULT_DB_PATH, collection_name: str = DEFAULT_COLLECTION):
        client = chromadb.PersistentClient(path=str(path))
        self.collection = client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    def upsert(self, records: list[dict[str, Any]]) -> int:
        if not records:
            return 0
        ids, documents, embeddings, metadatas = [], [], [], []
        for record in records:
            chunk_id = record.get("chunk_id")
            vector = record.get("embedding")
            text = record.get("text")
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("Every embedded chunk needs a chunk_id")
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Chunk {chunk_id} has no text")
            if not isinstance(vector, list) or not vector:
                raise ValueError(f"Chunk {chunk_id} has no embedding vector")
            ids.append(chunk_id)
            documents.append(text)
            embeddings.append(vector)
            metadatas.append(clean_metadata(record))
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(ids)

    def search(
        self,
        embedding: list[float],
        equipment_model: str,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        if not equipment_model.strip():
            raise ValueError("equipment_model is required for manual search")
        if top_k < 1:
            raise ValueError("top_k must be positive")
        count = min(top_k, self.collection.count())
        if count == 0:
            return []
        result = self.collection.query(
            query_embeddings=[embedding],
            n_results=count,
            where={"equipment_model": equipment_model},
            include=["documents", "metadatas", "distances"],
        )
        matches = []
        for chunk_id, text, metadata, distance in zip(
            result["ids"][0],
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        ):
            matches.append({"chunk_id": chunk_id, "text": text, "metadata": metadata, "distance": distance})
        return matches


def ingest_file(
    embedded_file: Path = DEFAULT_EMBEDDED_FILE,
    db_path: Path = DEFAULT_DB_PATH,
    collection_name: str = DEFAULT_COLLECTION,
) -> int:
    store = ManualVectorStore(db_path, collection_name)
    batch: list[dict[str, Any]] = []
    total = 0
    with embedded_file.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                batch.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSON in {embedded_file} at line {line_number}") from error
            if len(batch) == UPSERT_BATCH_SIZE:
                total += store.upsert(batch)
                batch.clear()
    if batch:
        total += store.upsert(batch)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_EMBEDDED_FILE)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    args = parser.parse_args()
    count = ingest_file(args.input, args.db_path, args.collection)
    print(f"Stored or updated {count} chunks in {args.db_path}")


if __name__ == "__main__":
    main()
