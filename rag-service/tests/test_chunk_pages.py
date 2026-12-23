import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.ingestion.chunk_pages import chunk_page, split_text  # noqa: E402


def test_chunk_page_keeps_model_page_and_section_metadata():
    page = {
        "manual_id": "TX450",
        "manual_name": "TX450_manual.pdf",
        "equipment_model": "TX-450",
        "page_number": 42,
        "source_type": "ocr",
        "ocr_confidence": 0.91,
        "document_sha256": "abc123",
        "text": "SAFETY\nIsolate the supply before inspection.\n\nCOOLING\nInspect the fan and radiator.",
    }

    chunks = chunk_page(page, chunk_size=100, overlap=10)

    assert len(chunks) == 2
    assert chunks[0]["section_heading"] == "SAFETY"
    assert chunks[1]["section_heading"] == "COOLING"
    assert all(chunk["page_number"] == 42 for chunk in chunks)
    assert all(chunk["equipment_model"] == "TX-450" for chunk in chunks)
    assert all(chunk["source_type"] == "ocr" for chunk in chunks)
    assert chunks[0]["chunk_id"] == "abc123:42:0"


def test_split_text_respects_size_and_overlap_validation():
    text = "word " * 120
    chunks = split_text(text, chunk_size=120, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk) <= 120 for chunk in chunks)

