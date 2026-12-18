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
HEADING = re.compile(r"^(\d+(?:\.\d+){1,3})\s+(.+)$", re.MULTILINE)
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


def extract_sections(path: Path) -> list[Section]:
    sections: list[Section] = []
    last: tuple[int, ...] | None = None  # id of the previous accepted heading
    for page_no, text in enumerate(_pages_text(Path(path)), start=1):
        matches = []
        for m in HEADING.finditer(text):
            title = m.group(2).strip()
            sid = tuple(int(n) for n in m.group(1).split("."))
            # Rejected matches are simply not split points, so they stay in the body
            ok = title[:1].isupper() and len(title) <= 80
            # after the first heading: later id, and same chapter or the next one
            if ok and last is not None:
                ok = sid > last and sid[0] in (last[0], last[0] + 1)
            if ok:
                matches.append(m)
                last = sid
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
