"""Extract searchable text from PDF manuals while preserving PDF page numbers.

Scanned pages are recorded with an empty text field for the OCR phase. Page
numbers in output are one-based, matching the numbers engineers see in a PDF
viewer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import fitz


DEFAULT_MANUALS_DIR = Path(__file__).resolve().parents[3] / "data" / "raw" / "manuals"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[3] / "data" / "processed"
DEFAULT_METADATA_FILE = Path(__file__).resolve().parents[3] / "data" / "manual_metadata.json"
MIN_SELECTABLE_CHARACTERS = 20


def clean_text(text: str) -> str:
    """Normalize whitespace without changing technical wording or punctuation."""
    text = text.replace("\x00", " ")
    return re.sub(r"[ \t]+", " ", text).strip()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_metadata(path: Path) -> dict[str, dict[str, Any]]:
    """Load optional metadata keyed by exact PDF filename."""
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Metadata file must contain a JSON object: {path}")
    return value


def extract_pdf(pdf_path: Path, metadata: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return one record per PDF page; no model metadata is guessed."""
    metadata = metadata or {}
    file_hash = sha256_file(pdf_path)
    records: list[dict[str, Any]] = []
    with fitz.open(pdf_path) as document:
        for index, page in enumerate(document):
            text = clean_text(page.get_text("text"))
            has_selectable_text = len(text) >= MIN_SELECTABLE_CHARACTERS
            records.append(
                {
                    "manual_id": metadata.get("manual_id"),
                    "manual_name": metadata.get("manual_name", pdf_path.name),
                    "equipment_model": metadata.get("equipment_model"),
                    "page_number": index + 1,
                    "source_type": "text" if has_selectable_text else "needs_ocr",
                    "text": text,
                    "document_sha256": file_hash,
                }
            )
    return records


def process_directory(manuals_dir: Path, output_dir: Path, metadata_file: Path) -> dict[str, int]:
    metadata_by_name = load_metadata(metadata_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_paths = sorted(manuals_dir.glob("*.pdf")) if manuals_dir.exists() else []
    if not pdf_paths:
        raise FileNotFoundError(f"No PDF manuals found in {manuals_dir}")

    summary = {"manuals": 0, "pages": 0, "text_pages": 0, "pages_needing_ocr": 0}
    for pdf_path in pdf_paths:
        records = extract_pdf(pdf_path, metadata_by_name.get(pdf_path.name))
        output_path = output_dir / f"{pdf_path.stem}.pages.jsonl"
        with output_path.open("w", encoding="utf-8", newline="\n") as stream:
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        summary["manuals"] += 1
        summary["pages"] += len(records)
        summary["text_pages"] += sum(record["source_type"] == "text" for record in records)
        summary["pages_needing_ocr"] += sum(record["source_type"] == "needs_ocr" for record in records)
        print(f"Processed {pdf_path.name}: {len(records)} pages -> {output_path.name}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuals-dir", type=Path, default=DEFAULT_MANUALS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--metadata-file", type=Path, default=DEFAULT_METADATA_FILE)
    args = parser.parse_args()
    summary = process_directory(args.manuals_dir, args.output_dir, args.metadata_file)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
