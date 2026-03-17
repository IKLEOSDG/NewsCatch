from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from docx import Document
from docx.shared import Pt


@dataclass(frozen=True)
class DocxMeta:
    title: Optional[str]
    date: Optional[str]
    url: str
    person: str
    source_id: str


def write_docx(*, path: Path, meta: DocxMeta, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()

    title = meta.title or "Remarks"
    doc.add_heading(title, level=1)

    info = []
    if meta.person:
        info.append(f"Person: {meta.person}")
    if meta.date:
        info.append(f"Date: {meta.date}")
    info.append(f"Source: {meta.source_id}")
    info.append(f"URL: {meta.url}")
    p = doc.add_paragraph("\n".join(info))
    for run in p.runs:
        run.font.size = Pt(10)

    doc.add_paragraph("")

    chunks = [c.strip() for c in text.replace("\r\n", "\n").split("\n\n") if c.strip()]
    if not chunks:
        chunks = [text.strip()]
    for chunk in chunks:
        doc.add_paragraph(chunk)

    doc.save(str(path))

