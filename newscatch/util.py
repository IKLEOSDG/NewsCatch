from __future__ import annotations

import datetime as dt
import hashlib
import re
import unicodedata
from urllib.parse import urlparse, urlunparse


def month_range(month: str) -> tuple[dt.date, dt.date]:
    m = re.fullmatch(r"(\d{4})-(\d{2})", month)
    if not m:
        raise ValueError("month must be YYYY-MM, e.g. 2026-03")
    year = int(m.group(1))
    mon = int(m.group(2))
    start = dt.date(year, mon, 1)
    if mon == 12:
        end = dt.date(year + 1, 1, 1) - dt.timedelta(days=1)
    else:
        end = dt.date(year, mon + 1, 1) - dt.timedelta(days=1)
    return start, end


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def canonicalize_url(url: str) -> str:
    p = urlparse(url)
    # drop fragment; keep query (some sites require it)
    return urlunparse((p.scheme, p.netloc, p.path, p.params, p.query, ""))


def slugify(text: str, *, max_len: int = 80) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if not text:
        return "document"
    if len(text) > max_len:
        text = text[:max_len].rstrip("-")
    return text
