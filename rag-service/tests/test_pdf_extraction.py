import sys
from pathlib import Path

import fitz

SERVICE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE_ROOT))

from app.ingestion import extract_pdfs  # noqa: E402


def test_extract_pdf_preserves_page_number_and_ocr_metadata(tmp_path, monkeypatch):
    pdf_path = tmp_path / "sample.pdf"
    document = fitz.open()
    text_page = document.new_page()
    text_page.insert_text((72, 72), "TX-450 maintenance instructions and safety checks")
    document.new_page()  # blank page triggers the OCR path
    document.save(pdf_path)
    document.close()

    monkeypatch.setattr(
        extract_pdfs.pytesseract,
        "image_to_data",
        lambda image, output_type: {
            "text": ["Inspect", "the", "cooling", "fan"],
            "conf": ["90", "80", "70", "60"],
        },
    )

    records = extract_pdfs.extract_pdf(
        pdf_path,
        {"manual_id": "TX450", "equipment_model": "TX-450"},
    )

    assert [record["page_number"] for record in records] == [1, 2]
    assert records[0]["source_type"] == "text"
    assert records[0]["equipment_model"] == "TX-450"
    assert records[1]["source_type"] == "ocr"
    assert records[1]["text"] == "Inspect the cooling fan"
    assert records[1]["ocr_confidence"] == 0.75

