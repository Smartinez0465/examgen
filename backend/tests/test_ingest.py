from pathlib import Path

from app.ingest import extract_sections

FIX = Path(__file__).parent / "fixtures"


def test_splits_on_section_headings():
    secs = extract_sections(FIX / "ch3_sample.pdf")
    assert [s.id for s in secs] == ["3.6.7", "3.6.8"]
    assert secs[1].title == "Switch Statements"
    assert "jump table" in secs[1].text.lower()


def test_image_falls_back_to_ocr():
    secs = extract_sections(FIX / "ch3_sample.png")
    assert any(s.id == "3.6.8" for s in secs)
