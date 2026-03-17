from __future__ import annotations

import asyncio
import datetime as dt
import re
from dataclasses import dataclass
from typing import Iterable, Optional
from urllib.parse import urljoin

import httpx

from .util import canonicalize_url


@dataclass(frozen=True)
class Candidate:
    url: str
    discovered_date: Optional[dt.date]
    source_id: str
    person: str


def _regex_list_match(patterns: list[str], text: str) -> bool:
    if not patterns:
        return True
    return any(re.search(p, text) for p in patterns)


def _regex_list_exclude(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


async def iter_sitemap_candidates(
    client: httpx.AsyncClient,
    *,
    source_id: str,
    person: str,
    sitemap_url: str,
    include_regex: list[str],
    exclude_regex: list[str],
    max_urls: int,
) -> list[Candidate]:
    import xml.etree.ElementTree as ET

    async def fetch_xml(url: str) -> str:
        r = await client.get(url, follow_redirects=True, timeout=30)
        r.raise_for_status()
        return r.text

    text = await fetch_xml(sitemap_url)
    root = ET.fromstring(text)

    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"

    candidates: list[Candidate] = []

    # sitemap index
    if root.tag.endswith("sitemapindex"):
        sitemap_locs = [n.findtext(f"{ns}loc") for n in root.findall(f"{ns}sitemap")]
        sitemap_locs = [x for x in sitemap_locs if x]
        for loc in sitemap_locs:
            if len(candidates) >= max_urls:
                break
            try:
                sub_text = await fetch_xml(str(loc))
                sub_root = ET.fromstring(sub_text)
            except Exception:
                continue
            for url_node in sub_root.findall(f"{ns}url"):
                if len(candidates) >= max_urls:
                    break
                loc_text = url_node.findtext(f"{ns}loc")
                if not loc_text:
                    continue
                u = canonicalize_url(loc_text.strip())
                if not _regex_list_match(include_regex, u) or _regex_list_exclude(exclude_regex, u):
                    continue
                lastmod = url_node.findtext(f"{ns}lastmod")
                d = None
                if lastmod:
                    try:
                        d = dt.date.fromisoformat(lastmod[:10])
                    except Exception:
                        d = None
                candidates.append(Candidate(url=u, discovered_date=d, source_id=source_id, person=person))
        return candidates

    # normal sitemap
    for url_node in root.findall(f"{ns}url"):
        if len(candidates) >= max_urls:
            break
        loc_text = url_node.findtext(f"{ns}loc")
        if not loc_text:
            continue
        u = canonicalize_url(loc_text.strip())
        if not _regex_list_match(include_regex, u) or _regex_list_exclude(exclude_regex, u):
            continue
        lastmod = url_node.findtext(f"{ns}lastmod")
        d = None
        if lastmod:
            try:
                d = dt.date.fromisoformat(lastmod[:10])
            except Exception:
                d = None
        candidates.append(Candidate(url=u, discovered_date=d, source_id=source_id, person=person))
    return candidates


async def iter_gdelt_candidates(
    client: httpx.AsyncClient,
    *,
    source_id: str,
    person: str,
    queries: list[str],
    start_date: dt.date,
    end_date: dt.date,
    max_urls: int,
) -> list[Candidate]:
    """
    Uses GDELT 2.1 DOC API for discovery. Returns URLs only; content extraction happens later.
    """
    base = "https://api.gdeltproject.org/api/v2/doc/doc"

    def dt_str(d: dt.date, end: bool = False) -> str:
        # GDELT expects YYYYMMDDHHMMSS
        if end:
            return d.strftime("%Y%m%d") + "235959"
        return d.strftime("%Y%m%d") + "000000"

    out: list[Candidate] = []
    seen: set[str] = set()

    for q in queries:
        start_record = 1
        while len(out) < max_urls:
            params = {
                "query": q,
                "mode": "ArtList",
                "format": "json",
                "startdatetime": dt_str(start_date, end=False),
                "enddatetime": dt_str(end_date, end=True),
                "maxrecords": 100,
                "startrecord": start_record,
                "sort": "datedesc",
            }
            # GDELT may rate-limit (429). Back off and retry a few times.
            backoff = 2.0
            r = None
            for attempt in range(6):
                r = await client.get(base, params=params, timeout=30)
                if r.status_code != 429:
                    break
                retry_after = r.headers.get("Retry-After")
                wait_s = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                await asyncio.sleep(min(wait_s, 60.0))
                backoff = min(backoff * 2.0, 60.0)
            if r is None:
                break
            if r.status_code == 429:
                # Return partial results instead of failing the whole source.
                break
            try:
                r.raise_for_status()
                data = r.json()
            except Exception:
                break
            articles = data.get("articles") or []
            if not articles:
                break
            for a in articles:
                u = a.get("url")
                if not u:
                    continue
                u = canonicalize_url(str(u))
                if u in seen:
                    continue
                seen.add(u)
                d = None
                seendate = a.get("seendate")
                if seendate and isinstance(seendate, str) and len(seendate) >= 8:
                    try:
                        d = dt.date.fromisoformat(f"{seendate[0:4]}-{seendate[4:6]}-{seendate[6:8]}")
                    except Exception:
                        d = None
                out.append(Candidate(url=u, discovered_date=d, source_id=source_id, person=person))
                if len(out) >= max_urls:
                    break
            start_record += len(articles)
            # be nice to the API
            await asyncio.sleep(0.4)
            if len(articles) < 100:
                break
    return out
