from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Optional

from bs4 import BeautifulSoup
from dateutil import parser as date_parser


@dataclass
class Extracted:
    title: Optional[str]
    date: Optional[dt.date]
    text: str
    language: Optional[str]


def _parse_date(s: str) -> Optional[dt.date]:
    try:
        return date_parser.parse(s).date()
    except Exception:
        return None


def extract_main(html: str, url: str) -> Extracted:
    # Prefer trafilatura metadata extraction (best for “全文”)
    try:
        import json

        import trafilatura

        j = trafilatura.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=False,
            output_format="json",
            with_metadata=True,
            favor_precision=False,
        )
        if j:
            data = json.loads(j)
            text = (data.get("text") or "").strip()
            title = (data.get("title") or None) if data.get("title") else None
            lang = (data.get("language") or None) if data.get("language") else None
            date = _parse_date(str(data.get("date"))) if data.get("date") else None
            if text:
                return Extracted(title=title, date=date, text=text, language=lang)
    except Exception:
        pass

    # Fallback: take all <p> content
    soup = BeautifulSoup(html, "lxml")
    title = None
    if soup.title and soup.title.get_text(strip=True):
        title = soup.title.get_text(strip=True)
    meta_date = None
    for key in [
        ("meta", {"property": "article:published_time"}),
        ("meta", {"name": "article:published_time"}),
        ("meta", {"name": "pubdate"}),
        ("meta", {"name": "publish-date"}),
        ("meta", {"name": "date"}),
    ]:
        tag = soup.find(key[0], key[1])
        if tag and tag.get("content"):
            meta_date = _parse_date(tag["content"])
            if meta_date:
                break

    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    text = "\n\n".join([p for p in paragraphs if p])
    return Extracted(title=title, date=meta_date, text=text.strip(), language=None)

