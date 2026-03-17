from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
import yaml
from langdetect import detect as lang_detect
from rich.console import Console
from tenacity import retry, stop_after_attempt, wait_exponential

from .extract import extract_main
from .sources import Candidate, iter_gdelt_candidates, iter_sitemap_candidates
from .state import StateStore
from .docx_writer import DocxMeta, write_docx
from .storage import JsonlWriter
from .util import canonicalize_url, sha256_text, slugify


console = Console()


@dataclass
class Source:
    id: str
    person: str
    kind: str  # sitemap | gdelt
    config: dict[str, Any]


def _in_range(d: dt.date, start: dt.date, end: dt.date) -> bool:
    return start <= d <= end


def _safe_lang(text: str) -> Optional[str]:
    try:
        return lang_detect(text)
    except Exception:
        return None


def _load_sources(path: Path) -> list[Source]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    sources = []
    for s in (data.get("sources") or []):
        sources.append(Source(id=s["id"], person=s["person"], kind=s["kind"], config=s))
    return sources


class HostLimiter:
    def __init__(self, per_host_concurrency: int, delay_seconds: float):
        self.per_host_concurrency = per_host_concurrency
        self.delay_seconds = delay_seconds
        self._sems: dict[str, asyncio.Semaphore] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}

    def _host(self, url: str) -> str:
        return urlparse(url).netloc.lower()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def acquire(self, url: str) -> asyncio.Semaphore:
        host = self._host(url)
        if host not in self._sems:
            self._sems[host] = asyncio.Semaphore(self.per_host_concurrency)
            self._locks[host] = asyncio.Lock()
            self._last[host] = 0.0
        sem = self._sems[host]
        await sem.acquire()
        # spacing (per host)
        async with self._locks[host]:
            now = asyncio.get_running_loop().time()
            gap = now - self._last[host]
            if gap < self.delay_seconds:
                await asyncio.sleep(self.delay_seconds - gap)
            self._last[host] = asyncio.get_running_loop().time()
        return sem


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.8, min=1, max=10))
async def _fetch(client: httpx.AsyncClient, url: str) -> httpx.Response:
    return await client.get(
        url,
        follow_redirects=True,
        timeout=30,
        headers={"User-Agent": "NewsCatch/0.1 (+research; respectful crawling)"},
    )


async def _process_one(
    client: httpx.AsyncClient,
    limiter: HostLimiter,
    state: StateStore,
    person_writer: Optional[JsonlWriter],
    index_writer: Optional[JsonlWriter],
    docx_root: Optional[Path],
    *,
    candidate: Candidate,
    start_date: dt.date,
    end_date: dt.date,
    lang_filter: Optional[str],
    strict_lang: bool,
    save_html: bool,
    html_dir: Path,
) -> None:
    url = canonicalize_url(candidate.url)
    if state.has(url):
        return
    state.mark_seen(url)

    sem = await limiter.acquire(url)
    try:
        r = await _fetch(client, url)
        http_status = r.status_code
        if http_status >= 400:
            state.mark_fetch(url, status="http_error", http_status=http_status, error=r.text[:2000])
            return

        html = r.text
        extracted = extract_main(html, url=url)
        if not extracted.text or len(extracted.text) < 200:
            state.mark_fetch(url, status="no_text", http_status=http_status)
            return

        pub_date = extracted.date or candidate.discovered_date
        if pub_date and not _in_range(pub_date, start_date, end_date):
            state.mark_fetch(url, status="out_of_range", http_status=http_status)
            return

        detected_lang = extracted.language or _safe_lang(extracted.text[:2000])
        if lang_filter:
            if not detected_lang:
                if strict_lang:
                    state.mark_fetch(url, status="lang_unknown_skip", http_status=http_status)
                    return
            elif detected_lang.lower() != lang_filter.lower():
                state.mark_fetch(url, status="lang_skip", http_status=http_status)
                return

        doc_id = sha256_text(url)
        if save_html:
            html_path = html_dir / f"{doc_id}.html"
            html_path.parent.mkdir(parents=True, exist_ok=True)
            html_path.write_text(html, encoding="utf-8", errors="ignore")

        docx_path = None
        if docx_root is not None:
            date_part = pub_date.isoformat() if pub_date else "unknown-date"
            title_part = slugify(extracted.title or "remarks")
            docx_path = docx_root / candidate.person / f"{date_part}__{title_part}__{doc_id[:10]}.docx"
            write_docx(
                path=docx_path,
                meta=DocxMeta(
                    title=extracted.title,
                    date=pub_date.isoformat() if pub_date else None,
                    url=url,
                    person=candidate.person,
                    source_id=candidate.source_id,
                ),
                text=extracted.text,
            )

        obj = {
            "id": doc_id,
            "person": candidate.person,
            "source_id": candidate.source_id,
            "url": url,
            "title": extracted.title,
            "date": pub_date.isoformat() if pub_date else None,
            "language": detected_lang,
            "text": extracted.text,
            "text_sha256": sha256_text(extracted.text),
            "fetched_utc": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "docx_path": str(docx_path) if docx_path is not None else None,
        }
        if person_writer is not None:
            person_writer.write(obj)
        if index_writer is not None:
            index_writer.write(
                {
                    "id": obj["id"],
                    "person": obj["person"],
                    "source_id": obj["source_id"],
                    "url": obj["url"],
                    "title": obj["title"],
                    "date": obj["date"],
                    "language": obj["language"],
                    "text_sha256": obj["text_sha256"],
                    "fetched_utc": obj["fetched_utc"],
                    "docx_path": obj["docx_path"],
                }
            )
        state.mark_fetch(url, status="ok", http_status=http_status)
    except Exception as e:
        state.mark_fetch(url, status="exception", error=str(e)[:2000])
    finally:
        sem.release()


async def _crawl_async(
    *,
    start_date: dt.date,
    end_date: dt.date,
    out_dir: Path,
    sources_path: Path,
    lang: Optional[str],
    strict_lang: bool,
    output_format: str,
    save_html: bool,
    max_pages_per_source: int,
    concurrency: int,
    per_host_concurrency: int,
    delay_seconds: float,
    state_db_path: Path,
) -> None:
    sources = _load_sources(sources_path)
    state = StateStore(state_db_path)

    month_folder = out_dir / f"{start_date:%Y-%m}"
    month_folder.mkdir(parents=True, exist_ok=True)
    html_dir = month_folder / "html"
    docx_root = month_folder / "docx"

    output_format = output_format.lower().strip()
    if output_format not in {"jsonl", "docx", "both"}:
        raise ValueError("output_format must be one of: jsonl, docx, both")

    writers: dict[str, Optional[JsonlWriter]] = {}
    for person in sorted({s.person for s in sources}):
        writers[person] = (
            JsonlWriter(month_folder / f"{person}.jsonl") if output_format in {"jsonl", "both"} else None
        )

    index_writer = JsonlWriter(month_folder / "index.jsonl")
    enable_docx = output_format in {"docx", "both"}
    docx_out = docx_root if enable_docx else None

    async with httpx.AsyncClient(
        headers={
            "User-Agent": "NewsCatch/0.1 (+research; respectful crawling)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
    ) as client:
        # discover candidates
        all_candidates: list[Candidate] = []
        for s in sources:
            try:
                if s.kind == "sitemap":
                    cs = await iter_sitemap_candidates(
                        client,
                        source_id=s.id,
                        person=s.person,
                        sitemap_url=s.config["sitemap_url"],
                        include_regex=s.config.get("include_regex") or [],
                        exclude_regex=s.config.get("exclude_regex") or [],
                        max_urls=max_pages_per_source,
                    )
                elif s.kind == "gdelt":
                    cs = await iter_gdelt_candidates(
                        client,
                        source_id=s.id,
                        person=s.person,
                        queries=s.config.get("queries") or [],
                        start_date=start_date,
                        end_date=end_date,
                        max_urls=max_pages_per_source,
                    )
                else:
                    console.print(f"[yellow]Skip unknown source kind:[/] {s.kind} ({s.id})")
                    continue
                all_candidates.extend(cs)
                console.print(f"[green]{s.id}[/] candidates: {len(cs)}")
            except Exception as e:
                console.print(f"[red]Source failed[/] {s.id}: {e}")

        # de-dup URLs
        dedup: dict[str, Candidate] = {}
        for c in all_candidates:
            u = canonicalize_url(c.url)
            if u not in dedup:
                dedup[u] = c
        candidates = list(dedup.values())
        console.print(f"Total unique candidates: {len(candidates)}")

        limiter = HostLimiter(per_host_concurrency=per_host_concurrency, delay_seconds=delay_seconds)
        sem_global = asyncio.Semaphore(concurrency)

        async def runner(c: Candidate):
            async with sem_global:
                await _process_one(
                    client,
                    limiter,
                    state,
                    writers[c.person],
                    index_writer=index_writer,
                    docx_root=docx_out,
                    candidate=c,
                    start_date=start_date,
                    end_date=end_date,
                    lang_filter=lang,
                    strict_lang=strict_lang,
                    save_html=save_html,
                    html_dir=html_dir,
                )

        await asyncio.gather(*(runner(c) for c in candidates))


def crawl(
    *,
    start_date: dt.date,
    end_date: dt.date,
    out_dir: Path,
    sources_path: Path,
    lang: Optional[str],
    strict_lang: bool,
    output_format: str,
    save_html: bool,
    max_pages_per_source: int,
    concurrency: int,
    per_host_concurrency: int,
    delay_seconds: float,
    state_db_path: Path,
) -> None:
    out_dir = Path(out_dir)
    sources_path = Path(sources_path)
    console.print(f"Crawling {start_date.isoformat()} .. {end_date.isoformat()}")
    asyncio.run(
        _crawl_async(
            start_date=start_date,
            end_date=end_date,
            out_dir=out_dir,
            sources_path=sources_path,
            lang=lang,
            strict_lang=strict_lang,
            output_format=output_format,
            save_html=save_html,
            max_pages_per_source=max_pages_per_source,
            concurrency=concurrency,
            per_host_concurrency=per_host_concurrency,
            delay_seconds=delay_seconds,
            state_db_path=state_db_path,
        )
    )
