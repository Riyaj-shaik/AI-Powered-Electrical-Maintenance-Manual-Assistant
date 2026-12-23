"""Split extracted manual pages into section-aware, page-cited text chunks."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterable


DEFAULT_PROCESSED_DIR = Path(__file__).resolve().parents[3] / "data" / "processed"
DEFAULT_CHUNK_SIZE = 1000
DEFAULT_OVERLAP = 150
HEADING_PATTERNS = (
    re.compile(r"^\d+(?:\.\d+)*\s+\S.{0,100}$"),
    re.compile(r"^(?:chapter|section|appendix)\s+[\w.-]+\b.{0,100}$", re.IGNORECASE),
)


def is_heading(line: str) -> bool:
    candidate = line.strip().rstrip(":")
    if not candidate or len(candidate) > 120 or len(candidate.split()) > 14:
        return False
    if any(pattern.match(candidate) for pattern in HEADING_PATTERNS):
        return True
    letters = [char for char in candidate if char.isalpha()]
    return len(letters) >= 4 and candidate == candidate.upper()


def split_sections(text: str) -> list[tuple[str | None, str]]:
    """Return heading/body pairs, preserving prose and headings verbatim."""
    sections: list[tuple[str | None, list[str]]] = []
    heading: str | None = None
    body: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if is_heading(line):
            if body:
                sections.append((heading, body))
            heading, body = line, [line]
        else:
            body.append(line)
    if body:
        sections.append((heading, body))
    if not sections and text.strip():
        sections.append((None, [text.strip()]))
    return [(section_heading, "\n".join(lines)) for section_heading, lines in sections]


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text near sentence/word boundaries while keeping bounded overlap."""
    if chunk_size < 100:
        raise ValueError("chunk_size must be at least 100 characters")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")
    if len(text) <= chunk_size:
        return [text] if text.strip() else []

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = max(
                text.rfind(". ", start + chunk_size // 2, end),
                text.rfind("; ", start + chunk_size // 2, end),
                text.rfind("\n", start + chunk_size // 2, end),
                text.rfind(" ", start + chunk_size // 2, end),
            )
            if boundary > start:
                end = boundary + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        next_start = max(start + 1, end - overlap)
        while next_start < len(text) and text[next_start].isspace():
            next_start += 1
        start = next_start
    return chunks


def chunk_page(
    page: dict[str, Any], chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP
) -> list[dict[str, Any]]:
    """Create chunks that retain all source metadata and the original page number."""
    text = str(page.get("text", "")).strip()
    if not text:
        return []
    output: list[dict[str, Any]] = []
    for section_heading, section_text in split_sections(text):
        for piece in split_text(section_text, chunk_size, overlap):
            chunk_index = len(output)
            output.append(
                {
                    "chunk_id": f"{page.get('document_sha256', page.get('manual_name', 'manual'))}:"
                    f"{page.get('page_number', 0)}:{chunk_index}",
                    "text": piece,
                    "section_heading": section_heading,
                    "manual_id": page.get("manual_id"),
                    "manual_name": page.get("manual_name"),
                    "equipment_model": page.get("equipment_model"),
                    "page_number": page.get("page_number"),
                    "source_type": page.get("source_type"),
                    "ocr_confidence": page.get("ocr_confidence"),
                    "document_sha256": page.get("document_sha256"),
                    "chunk_index": chunk_index,
                }
            )
    return output


def read_pages(paths: Iterable[Path]) -> Iterable[dict[str, Any]]:
    for path in paths:
        with path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if line.strip():
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError as error:
                        raise ValueError(f"Invalid JSON in {path} at line {line_number}") from error


def chunk_files(input_paths: list[Path], output_path: Path, chunk_size: int, overlap: int) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for page in read_pages(input_paths):
            for chunk in chunk_page(page, chunk_size, overlap):
                stream.write(json.dumps(chunk, ensure_ascii=False) + "\n")
                count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_PROCESSED_DIR / "chunks.jsonl")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP)
    args = parser.parse_args()
    input_paths = sorted(args.input_dir.glob("*.pages.jsonl"))
    if not input_paths:
        raise FileNotFoundError(f"No extracted page files found in {args.input_dir}")
    count = chunk_files(input_paths, args.output, args.chunk_size, args.overlap)
    print(f"Wrote {count} chunks to {args.output}")


if __name__ == "__main__":
    main()
