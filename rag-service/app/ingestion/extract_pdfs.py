"""Extract searchable text from PDF manuals while preserving PDF page numbers.

Pages without enough selectable text are rendered and processed by Tesseract.
Page numbers in output are one-based, matching PDF viewers.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
from pathlib import Path
from typing import Any

import fitz
from PIL import Image
import pytesseract
from pytesseract import Output


DEFAULT_MANUALS_DIR = Path(__file__).resolve().parents[3] / "data" / "raw" / "manuals"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[3] / "data" / "processed"
DEFAULT_METADATA_FILE = Path(__file__).resolve().parents[3] / "data" / "manual_metadata.json"
MIN_SELECTABLE_CHARACTERS = 20
DEFAULT_OCR_DPI = 250


def configure_tesseract(command: str | None = None) -> None:
    """Use an explicit executable path when Tesseract is not on PATH."""
    configured = command or os.environ.get("TESSERACT_CMD")
    if configured:
        pytesseract.pytesseract.tesseract_cmd = configured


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


def extract_pdf(
    pdf_path: Path,
    metadata: dict[str, Any] | None = None,
    ocr_dpi: int = DEFAULT_OCR_DPI,
) -> list[dict[str, Any]]:
    """Extract selectable text or OCR each scanned page; never guess model metadata."""
    if ocr_dpi < 100 or ocr_dpi > 600:
        raise ValueError("OCR DPI must be between 100 and 600")
    metadata = metadata or {}
    file_hash = sha256_file(pdf_path)
    records: list[dict[str, Any]] = []
    with fitz.open(pdf_path) as document:
        for index, page in enumerate(document):
            text = clean_text(page.get_text("text"))
            has_selectable_text = len(text) >= MIN_SELECTABLE_CHARACTERS
            source_type = "text" if has_selectable_text else "needs_ocr"
            ocr_confidence = None
            if not has_selectable_text:
                scale = ocr_dpi / 72
                pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                ocr_data = pytesseract.image_to_data(image, output_type=Output.DICT)
                recognized = clean_text(" ".join(ocr_data["text"]))
                confidence_values = []
                for raw_confidence in ocr_data["conf"]:
                    try:
                        confidence = float(raw_confidence)
                    except (TypeError, ValueError):
                        continue
                    if confidence >= 0:
                        confidence_values.append(confidence / 100)
                if recognized:
                    text = recognized
                    source_type = "ocr"
                    ocr_confidence = (
                        round(sum(confidence_values) / len(confidence_values), 4)
                        if confidence_values
                        else None
                    )
            records.append(
                {
                    "manual_id": metadata.get("manual_id") or file_hash[:12],
                    "manual_name": metadata.get("manual_name", pdf_path.name),
                    "original_filename": pdf_path.name,
                    "equipment_model": metadata.get("equipment_model"),
                    "page_number": index + 1,
                    "source_type": source_type,
                    "ocr_confidence": ocr_confidence,
                    "text": text,
                    "document_sha256": file_hash,
                }
            )
    return records


def process_directory(
    manuals_dir: Path,
    output_dir: Path,
    metadata_file: Path,
    ocr_dpi: int = DEFAULT_OCR_DPI,
) -> dict[str, int]:
    metadata_by_name = load_metadata(metadata_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_paths = sorted(manuals_dir.glob("*.pdf")) if manuals_dir.exists() else []
    if not pdf_paths:
        raise FileNotFoundError(f"No PDF manuals found in {manuals_dir}")

    summary = {"manuals": 0, "pages": 0, "text_pages": 0, "ocr_pages": 0, "pages_needing_ocr": 0}
    for pdf_path in pdf_paths:
        records = extract_pdf(pdf_path, metadata_by_name.get(pdf_path.name), ocr_dpi)
        output_path = output_dir / f"{pdf_path.stem}.pages.jsonl"
        with output_path.open("w", encoding="utf-8", newline="\n") as stream:
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        summary["manuals"] += 1
        summary["pages"] += len(records)
        summary["text_pages"] += sum(record["source_type"] == "text" for record in records)
        summary["ocr_pages"] += sum(record["source_type"] == "ocr" for record in records)
        summary["pages_needing_ocr"] += sum(record["source_type"] == "needs_ocr" for record in records)
        print(f"Processed {pdf_path.name}: {len(records)} pages -> {output_path.name}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manuals-dir", type=Path, default=DEFAULT_MANUALS_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--metadata-file", type=Path, default=DEFAULT_METADATA_FILE)
    parser.add_argument("--ocr-dpi", type=int, default=DEFAULT_OCR_DPI)
    parser.add_argument(
        "--tesseract-cmd",
        help="Path to tesseract.exe if it is not on PATH (or set TESSERACT_CMD)",
    )
    args = parser.parse_args()
    configure_tesseract(args.tesseract_cmd)
    summary = process_directory(args.manuals_dir, args.output_dir, args.metadata_file, args.ocr_dpi)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
