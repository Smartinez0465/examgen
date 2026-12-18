from pydantic import BaseModel


class Section(BaseModel):
    id: str      # e.g. "3.6.8"
    title: str   # e.g. "Switch Statements"
    text: str    # body text under the heading
    page: int    # page number where the heading appears
