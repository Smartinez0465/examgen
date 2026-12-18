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


def test_high_id_false_accept_guarded(tmp_path):
    secs = extract_sections(_pdf(tmp_path, [
        "3.6.7 Loops", "body", "10.5 Seconds elapsed", "more body", "3.6.8 Switch Statements", "jump",
    ]))
    assert [s.id for s in secs] == ["3.6.7", "3.6.8"]
    assert "10.5 Seconds elapsed" in secs[0].text


def test_sibling_and_child_split(tmp_path):
    secs = extract_sections(_pdf(tmp_path, ["3.6.8 Switch Statements", "a", "3.7 Procedures", "b", "3.7.1 Stack Frames", "c"]))
    assert [s.id for s in secs] == ["3.6.8", "3.7", "3.7.1"]


def test_rejected_line_on_next_page_stays_in_previous(tmp_path):
    secs = extract_sections(_pdf(tmp_path, ["3.6 Real Heading", "body"], ["2.5 times faster", "rest"]))
    assert [s.id for s in secs] == ["3.6"]
    assert "2.5 times faster" in secs[0].text


def test_false_first_headings(tmp_path):
    for bad in ("1.5 Times faster than before", "3.14 Seconds elapsed"):
        secs = extract_sections(_pdf(tmp_path, [bad, "x", "3.6.7 Loops", "a", "3.6.8 Switch Statements", "b"]))
        assert [s.id for s in secs] == ["3.6.7", "3.6.8"], bad


def test_same_chapter_false_accept(tmp_path):
    secs = extract_sections(_pdf(tmp_path, [
        "3.6.7 Loops", "a", "3.10 Floating point is fun", "b", "3.6.8 Switch Statements", "c", "3.7 Procedures", "d"]))
    assert [s.id for s in secs] == ["3.6.7", "3.6.8", "3.7"]


def test_bare_number_line_is_not_heading(tmp_path):
    secs = extract_sections(_pdf(tmp_path, ["3.6 Real Heading", "3.14", "Foo bar", "tail"]))
    assert [s.id for s in secs] == ["3.6"]


def test_title_filter():
    from app.ingest import _is_title
    assert not _is_title("") and not _is_title("times") and not _is_title("A" * 81) and _is_title("Loops")


def test_contents_page_lines_are_not_headings(tmp_path):
    secs = extract_sections(_pdf(
        tmp_path,
        ["3.1 A Historical Perspective 202", "3.2 Program Encodings 205"],
        ["3.1 A Historical Perspective", "history body text here", "3.2 Program Encodings", "encodings body text"],
    ))
    assert [s.id for s in secs] == ["3.1", "3.2"]
    assert [s.title for s in secs] == ["A Historical Perspective", "Program Encodings"]
    assert "history body" in secs[0].text and "encodings body" in secs[1].text


# --- Real CS:APP ch.3 scan (chapter 3-350.pdf): OCR puts most headings on two lines ---

def _sections(monkeypatch, *pages):
    import app.ingest as ingest
    monkeypatch.setattr(ingest, "_pages_text", lambda path: list(pages))
    return extract_sections("scan.pdf")


def test_heading_split_across_two_lines(tmp_path):
    secs = extract_sections(_pdf(tmp_path, ["3.6 Control", "control body", "3.6.1", "Condition Codes", "cc body"]))
    assert [s.id for s in secs] == ["3.6", "3.6.1"]
    assert secs[1].title == "Condition Codes"
    assert secs[1].text == "cc body"


def test_ocr_junk_between_id_and_title_is_dropped(monkeypatch):
    secs = _sections(monkeypatch, "3.5 Arithmetic \xb7and Logical\nbody\n3.6.3 \xb7Jump Instructions\njump body\n3.6.4 \ufffdEncodings\nx")
    assert [s.title for s in secs] == ["Arithmetic and Logical", "Jump Instructions", "Encodings"]


def test_headings_lost_by_ocr_do_not_break_the_chain(monkeypatch):
    # 3.8 and 3.8.1 are missing from the scan's text: 3.7.6 -> 3.8.2 must still chain
    secs = _sections(monkeypatch, "3.7.6\nRecursive Procedures\na\n3.8.2 Pointer Arithmetic\nb\n3.8.3\nNested Arrays\nc")
    assert [s.id for s in secs] == ["3.7.6", "3.8.2", "3.8.3"]


def test_implausible_jump_is_not_a_heading(monkeypatch):
    # 3.6 -> 3.14 would skip eight sections: a number in the body, not a heading
    secs = _sections(monkeypatch, "3.6 Control\nbody\n3.14\nFoo bar\ntail")
    assert [s.id for s in secs] == ["3.6"]
    assert "Foo bar" in secs[0].text
