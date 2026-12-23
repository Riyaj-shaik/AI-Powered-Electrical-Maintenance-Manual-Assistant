"""Generate local, normalized sentence-transformer embeddings for chunks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterator

from sentence_transformers import SentenceTransformer


DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_INPUT = Path(__file__).resolve().parents[3] / "data" / "processed" / "chunks.jsonl"
DEFAULT_OUTPUT = Path(__file__).resolve().parents[3] / "data" / "processed" / "embedded_chunks.jsonl"


def iter_chunks(path: Path) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSON in {path} at line {line_number}") from error
            if not isinstance(chunk.get("text"), str) or not chunk["text"].strip():
                raise ValueError(f"Chunk at {path}:{line_number} has no text")
            yield chunk


def embed_file(input_path: Path, output_path: Path, model_name: str, batch_size: int) -> int:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    model = SentenceTransformer(model_name, device="cpu")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    chunk_batch: list[dict[str, Any]] = []
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for chunk in iter_chunks(input_path):
            chunk_batch.append(chunk)
            if len(chunk_batch) >= batch_size:
                written += write_batch(stream, model, chunk_batch, model_name, batch_size)
                chunk_batch = []
        if chunk_batch:
            written += write_batch(stream, model, chunk_batch, model_name, batch_size)
    if written == 0:
        raise ValueError(f"No chunks found in {input_path}")
    return written


def write_batch(stream, model, chunks, model_name: str, batch_size: int) -> int:
    vectors = model.encode(
        [chunk["text"] for chunk in chunks],
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    for chunk, vector in zip(chunks, vectors):
        record = {**chunk, "embedding_model": model_name, "embedding": vector.tolist()}
        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    return len(chunks)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()
    count = embed_file(args.input, args.output, args.model, args.batch_size)
    print(f"Embedded {count} chunks using {args.model}")


if __name__ == "__main__":
    main()
