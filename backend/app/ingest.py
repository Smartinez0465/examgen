import re
import shutil
from pathlib import Path

import pymupdf
import pytesseract
from PIL import Image

from .schemas import Section

# The Windows installer doesn't add Tesseract to PATH; fall back to its default location
_WIN_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
if not shutil.which("tesseract") and _WIN_TESSERACT.exists():
    pytesseract.pytesseract.tesseract_cmd = str(_WIN_TESSERACT)

# A line that starts with a section number like 3.6 or 3.6.8, then a title
HEADING = re.compile(r"^(\d+(?:\.\d+){1,3})[ \t]+(.+)$", re.MULTILINE)
IMAGE_EXTS = {".png", ".jpg", ".jpeg"}


def _pages_text(path: Path) -> list[str]:
    """Return the text of each page, using OCR when there is no text layer."""
    if path.suffix.lower() in IMAGE_EXTS:
        return [pytesseract.image_to_string(Image.open(path))]
    pages = []
    with pymupdf.open(path) as doc:
        for page in doc:
            text = page.get_text()
            if len(text.strip()) < 20:  # scanned page: render it and OCR it
                pix = page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                text = pytesseract.image_to_string(img)
            pages.append(text)
    return pages


def extract_text(path: Path) -> str:
    return "\n".join(_pages_text(Path(path)))


def _is_title(title: str) -> bool:
    return title[:1].isupper() and len(title) <= 80 and not re.search(r"\s\d+$", title)


def _id(m) -> tuple[int, ...]:
    return tuple(int(n) for n in m.group(1).split("."))


def _kept_headings(pages: list[str]) -> set[tuple[int, int]]:
    """Longest chain of candidate headings whose ids strictly increase, each step
    staying in the same chapter or the next (document order; ties: earliest start).
    Returns (page_no, match_start) keys. ponytail: O(n^2) DP, fine for one chapter."""
    cands = [(pn, m) for pn, t in enumerate(pages, 1) for m in HEADING.finditer(t)
             if _is_title(m.group(2).strip())]
    ids = [_id(c[1]) for c in cands]
    n = len(cands)
    length, nxt = [1] * n, [-1] * n  # best chain starting at i
    for i in range(n - 1, -1, -1):
        a = ids[i]
        for j in range(i + 1, n):
            b = ids[j]
            if b > a and b[0] - a[0] in (0, 1) and length[j] + 1 > length[i]:
                length[i], nxt[i] = length[j] + 1, j
    kept, i = set(), max(range(n), key=lambda k: (length[k], -k), default=None)
    while i is not None and i != -1:
        kept.add((cands[i][0], cands[i][1].start()))
        i = nxt[i]
    return kept


def extract_sections(path: Path) -> list[Section]:
    sections: list[Section] = []
    pages = _pages_text(Path(path))
    kept = _kept_headings(pages)
    for page_no, text in enumerate(pages, start=1):
        # Rejected candidates are not split points, so their text stays in the body
        matches = [m for m in HEADING.finditer(text) if (page_no, m.start()) in kept]
        # Text before the first heading on a page continues the previous section
        before = text[: matches[0].start()] if matches else text
        if sections and before.strip():
            sections[-1].text += "\n" + before.strip()
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sections.append(Section(
                id=m.group(1),
                title=m.group(2).strip(),
                text=text[m.end():end].strip(),
                page=page_no,
            ))
    return sections
