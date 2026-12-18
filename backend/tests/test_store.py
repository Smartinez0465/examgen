from pathlib import Path

from app import store
from app.ingest import extract_sections

FIXTURE = Path(__file__).parent / "fixtures" / "ch3_sample.pdf"


def test_index_search_and_topics(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    sections = extract_sections(FIXTURE)
    store.index_sections("cs350", sections)

    assert store.search("cs350", "jump table")[0].id == "3.6.8"
    topics = store.list_topics("cs350")
    assert [t.id for t in topics] == ["3.6.7", "3.6.8"]
    assert all(t.text == "" for t in topics)
