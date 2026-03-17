from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Optional

import typer

from .crawl import crawl
from .util import month_range

app = typer.Typer(add_completion=False, help="NewsCatch: crawl full English transcripts/remarks/statements.")


def _default_month() -> str:
    return dt.date.today().strftime("%Y-%m")


@app.command("crawl")
def crawl_cmd(
    month: str = typer.Option(_default_month(), help="Target month in YYYY-MM (e.g. 2026-03)"),
    out: Path = typer.Option(Path("./data"), help="Output directory"),
    sources: Path = typer.Option(Path("./sources.yaml"), help="Sources YAML config"),
    lang: Optional[str] = typer.Option("en", help="Language filter (e.g. en). Empty means no filter"),
    strict_lang: bool = typer.Option(
        False, "--strict-lang", help="Strict language mode: skip when language is unknown"
    ),
    output_format: str = typer.Option("docx", help="Output format: docx/jsonl/both (default: docx)"),
    save_html: bool = typer.Option(False, help="Save raw HTML snapshots"),
    max_pages_per_source: int = typer.Option(500, help="Max candidate pages per source"),
    concurrency: int = typer.Option(8, help="Global concurrency"),
    per_host_concurrency: int = typer.Option(2, help="Per-host concurrency"),
    delay_seconds: float = typer.Option(0.5, help="Delay between requests per host (seconds)"),
    state_db: Path = typer.Option(Path("./state.sqlite3"), help="SQLite state DB for incremental crawling"),
):
    start, end = month_range(month)
    crawl(
        start_date=start,
        end_date=end,
        out_dir=out,
        sources_path=sources,
        lang=lang,
        strict_lang=strict_lang,
        output_format=output_format,
        save_html=save_html,
        max_pages_per_source=max_pages_per_source,
        concurrency=concurrency,
        per_host_concurrency=per_host_concurrency,
        delay_seconds=delay_seconds,
        state_db_path=state_db,
    )


@app.command("range")
def range_cmd(
    start: str = typer.Option(..., help="Start date YYYY-MM-DD"),
    end: str = typer.Option(..., help="End date YYYY-MM-DD (inclusive)"),
    out: Path = typer.Option(Path("./data"), help="Output directory"),
    sources: Path = typer.Option(Path("./sources.yaml"), help="Sources YAML config"),
    lang: Optional[str] = typer.Option("en", help="Language filter (e.g. en). Empty means no filter"),
    strict_lang: bool = typer.Option(
        False, "--strict-lang", help="Strict language mode: skip when language is unknown"
    ),
    output_format: str = typer.Option("docx", help="Output format: docx/jsonl/both (default: docx)"),
    save_html: bool = typer.Option(False, help="Save raw HTML snapshots"),
    max_pages_per_source: int = typer.Option(500, help="Max candidate pages per source"),
    concurrency: int = typer.Option(8, help="Global concurrency"),
    per_host_concurrency: int = typer.Option(2, help="Per-host concurrency"),
    delay_seconds: float = typer.Option(0.5, help="Delay between requests per host (seconds)"),
    state_db: Path = typer.Option(Path("./state.sqlite3"), help="SQLite state DB for incremental crawling"),
):
    start_date = dt.date.fromisoformat(start)
    end_date = dt.date.fromisoformat(end)
    crawl(
        start_date=start_date,
        end_date=end_date,
        out_dir=out,
        sources_path=sources,
        lang=lang,
        strict_lang=strict_lang,
        output_format=output_format,
        save_html=save_html,
        max_pages_per_source=max_pages_per_source,
        concurrency=concurrency,
        per_host_concurrency=per_host_concurrency,
        delay_seconds=delay_seconds,
        state_db_path=state_db,
    )
