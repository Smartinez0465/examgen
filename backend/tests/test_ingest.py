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


def _pdf(tmp_path, *pages):
    import pymupdf
    doc = pymupdf.open()
    for lines in pages:
        doc.new_page().insert_text((50, 72), "\n".join(lines), fontsize=11)
    p = tmp_path / "t.pdf"
    doc.save(p)
    return p


def test_real_headings_still_split(tmp_path):
    secs = extract_sections(_pdf(tmp_path, ["3.6.7 Loops", "while loops here and more words", "3.6.8 Switch Statements", "jump table body text"]))
    assert [s.id for s in secs] == ["3.6.7", "3.6.8"]


def test_heading_like_body_lines_rejected(tmp_path):
    secs = extract_sections(_pdf(tmp_path, [
        "3.6.7 Loops", "3.14 0.5 2.7", "2.5 times faster than before", "tail text here",
    ]))
    assert [s.id for s in secs] == ["3.6.7"]
    assert "3.14 0.5 2.7" in secs[0].text and "2.5 times faster" in secs[0].text


def test_decreasing_id_is_body(tmp_path):
    secs = extract_sections(_pdf(tmp_path, [
        "3.6.8 Switch Statements", "body one here", "3.4 Accessing Information", "body two here",
    ]))
    assert [s.id for s in secs] == ["3.6.8"]
    assert "3.4 Accessing Information" in secs[0].text and "body two" in secs[0].text


def test_long_title_is_body(tmp_path):
    long = "3.7 " + "Word " * 20
    secs = extract_sections(_pdf(tmp_path, ["3.6 Real Heading", "body here text", long]))
    assert [s.id for s in secs] == ["3.6"]
    assert "Word Word" in secs[0].text
