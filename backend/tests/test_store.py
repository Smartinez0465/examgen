from pathlib import Path

from app import store
from app.ingest import extract_sections
from app.schemas import Section

FIXTURE = Path(__file__).parent / "fixtures" / "ch3_sample.pdf"


def test_index_search_and_topics(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    sections = extract_sections(FIXTURE)
    store.index_sections("cs350", sections)

    assert store.search("cs350", "jump table")[0].id == "3.6.8"
    topics = store.list_topics("cs350")
    assert [t.id for t in topics] == ["3.6.7", "3.6.8"]
    assert all(t.text == "" for t in topics)


def sec(id, text):
    return Section(id=id, title=f"T{id}", text=text, page=1)


def test_duplicate_ids_in_one_batch(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    store.index_sections("c", [sec("3.1", "bytes and words"), sec("3.2", "registers"), sec("3.1", "more on bytes")])
    assert [t.id for t in store.list_topics("c")] == ["3.1", "3.2"]
    assert sorted(store.all_text("c")) == ["bytes and words", "more on bytes", "registers"]


def test_separate_uploads_both_kept_in_upload_order(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    store.index_sections("c", [sec("3.6", "jump tables for switch statements")])
    store.index_sections("c", [sec("3.4", "stack frames and procedure calls"), sec("3.6", "conditional moves")])
    assert [t.id for t in store.list_topics("c")] == ["3.6", "3.4"]
    found = {s.text for s in store.search("c", "switch jump table conditional move", k=8)}
    assert {"jump tables for switch statements", "conditional moves"} <= found


def test_reupload_is_idempotent_but_new_content_with_same_id_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    batch = [sec("3.1", "bytes and words"), sec("3.2", "registers"), sec("3.1", "bytes and words")]
    store.index_sections("c", batch)
    store.index_sections("c", batch)
    assert sorted(store.all_text("c")) == ["bytes and words", "registers"]
    assert [t.id for t in store.list_topics("c")] == ["3.1", "3.2"]
    store.index_sections("c", [sec("3.1", "different text"), sec("3.0", "new")])
    assert len(store.all_text("c")) == 4
    assert [t.id for t in store.list_topics("c")] == ["3.1", "3.2", "3.0"]
