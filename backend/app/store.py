import os
import re
import uuid
from pathlib import Path

import chromadb

from app.schemas import Section

DATA_DIR = Path(os.environ.get("EXAMGEN_DATA_DIR", "data"))


def _collection(course_id: str):
    # Read DATA_DIR at call time so tests can redirect it.
    # Chroma names: 3-512 chars of [a-zA-Z0-9._-], start/end alphanumeric.
    name = "c_" + re.sub(r"[^a-zA-Z0-9._-]", "_", course_id) + "_c"
    return chromadb.PersistentClient(path=str(DATA_DIR)).get_or_create_collection(name)


def _to_section(meta: dict, text: str) -> Section:
    return Section(id=meta["id"], title=meta["title"], text=text, page=meta["page"])


def index_sections(course_id: str, sections: list[Section]) -> None:
    if not sections:
        return
    col = _collection(course_id)
    start = col.count()   # keeps "order" increasing across uploads
    # Section ids repeat (textbook + slides, or a heading id seen twice), so each chunk gets its own doc id
    col.add(
        ids=[f"{s.id}#{uuid.uuid4().hex}" for s in sections],
        documents=[s.text for s in sections],
        metadatas=[
            {"id": s.id, "title": s.title, "page": s.page, "order": start + i}
            for i, s in enumerate(sections)
        ],
    )


def search(course_id: str, query: str, k: int = 4) -> list[Section]:
    col = _collection(course_id)
    if col.count() == 0:
        return []
    r = col.query(query_texts=[query], n_results=min(k, col.count()))
    return [_to_section(m, d) for m, d in zip(r["metadatas"][0], r["documents"][0])]


def list_topics(course_id: str) -> list[Section]:
    metas = _collection(course_id).get(include=["metadatas"])["metadatas"]
    first: dict[str, Section] = {}   # each section id once, at its first occurrence
    for m in sorted(metas, key=lambda m: m["order"]):
        first.setdefault(m["id"], _to_section(m, ""))
    return list(first.values())


def all_text(course_id: str) -> list[str]:
    """Every indexed chunk's text, for the no-copying check."""
    return _collection(course_id).get(include=["documents"])["documents"]
