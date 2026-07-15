from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from .config import ScraperConfig
from .database import TileDatabase
from .geojson_filter import filter_tiles_with_geojson
from .logging_setup import setup_logging
from .manifest import generate_manifest
from .mbtiles import export_mbtiles as export_mbtiles_file
from .planner import build_plan_summary, human_bytes, lake_ranges
from .ranges import plan_tiles
from .scraper import Scraper
from .verification import verify_dataset

app = typer.Typer(no_args_is_help=True)
console = Console()

LakeOpt = Annotated[list[str] | None, typer.Option("--lake", help="Lake name; repeat or use all.")]


def notice() -> None:
    console.print(
        "[yellow]Before scraping, confirm automated downloading, bulk storage, and later use are "
        "permitted by the provider's terms, licensing, and access rules.[/yellow]"
    )
    console.print(
        "This tool does not implement authentication bypasses, anti-bot circumvention, proxy "
        "rotation, CAPTCHA bypassing, evasive header spoofing, or access-control defeat."
    )


def make_config(
    output: Path,
    zoom: int,
    concurrency: int,
    requests_per_second: float,
    timeout: float,
    max_attempts: int,
    overwrite: bool = False,
    dry_run: bool = False,
) -> ScraperConfig:
    return ScraperConfig(
        output=output,
        zoom=zoom,
        concurrency=concurrency,
        requests_per_second=requests_per_second,
        timeout=timeout,
        max_attempts=max_attempts,
        overwrite=overwrite,
        dry_run=dry_run,
    )


@app.command()
def plan(
    lake: LakeOpt = None,
    zoom: int = 16,
    output: Path = Path("dataset"),
    limit: int | None = None,
    start_x: int | None = None,
    end_x: int | None = None,
    start_y: int | None = None,
    end_y: int | None = None,
) -> None:
    summary = build_plan_summary(lake, zoom, output, limit, start_x, end_x, start_y, end_y)
    table = Table("Metric", "Value")
    table.add_row("Selected lakes", ", ".join(summary.lakes))
    table.add_row("Zoom", str(summary.zoom))
    table.add_row("Raw coordinate count", f"{summary.raw_count:,}")
    table.add_row("Unique coordinate count", f"{summary.unique_count:,}")
    table.add_row("Overlap count", f"{summary.overlap_count:,}")
    table.add_row("Estimated request count", f"{summary.unique_count:,}")
    table.add_row("Free space", human_bytes(summary.free_bytes))
    for label, bytes_value in summary.estimates.items():
        table.add_row(f"Storage at {label}/tile", human_bytes(bytes_value))
    console.print(table)
    console.print(lake_ranges(summary.lakes))
    if any(value > summary.free_bytes for value in summary.estimates.values()):
        console.print(
            "[red]Warning: one or more storage estimates exceed available free space.[/red]"
        )


@app.command()
def scrape(
    lake: LakeOpt = None,
    zoom: int = 16,
    output: Path = Path("dataset"),
    concurrency: int = 4,
    requests_per_second: float = 2.0,
    timeout: float = 30.0,
    max_attempts: int = 5,
    limit: int | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
    start_x: int | None = None,
    end_x: int | None = None,
    start_y: int | None = None,
    end_y: int | None = None,
    log_level: str = "INFO",
    geojson: Path | None = None,
) -> None:
    notice()
    config = make_config(
        output, zoom, concurrency, requests_per_second, timeout, max_attempts, overwrite, dry_run
    )
    config.metadata_dir.mkdir(parents=True, exist_ok=True)
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(config.logs_dir, log_level)
    selected_tiles = plan_tiles(lake, zoom, limit, start_x, end_x, start_y, end_y)
    if geojson is not None:
        selected_tiles = filter_tiles_with_geojson(selected_tiles, geojson)
    db = TileDatabase(config.db_path)
    try:
        db.reset_stale_downloading()
        db.upsert_planned(selected_tiles, config.url_template)
        scraper = Scraper(config, db)
        removed = scraper.cleanup_part_files()
        synced = scraper.sync_existing_files()
        console.print(
            f"Planned {len(selected_tiles):,} unique tiles. "
            f"Removed {removed} .part files; synced {synced} existing files."
        )
        if dry_run:
            console.print("Dry run: no network requests or files downloaded.")
            return
        asyncio.run(scraper.run())
        manifest = generate_manifest(db, config, lake or ["all"], geojson is not None)
        console.print(f"Done. Completed {manifest['completed_count']:,} tiles.")
    finally:
        db.close()


@app.command()
def status(output: Path = Path("dataset")) -> None:
    db = TileDatabase(output / "metadata" / "tiles.sqlite3")
    try:
        summary = db.summary()
        table = Table("Status", "Count")
        for status_name, count in sorted(summary["by_status"].items()):
            table.add_row(status_name, f"{count:,}")
        table.add_row("total", f"{summary['total']:,}")
        table.add_row("bytes", human_bytes(int(summary["total_bytes"])))
        console.print(table)
    finally:
        db.close()


@app.command()
def retry(
    status: str = typer.Option("failed", "--status"),
    output: Path = Path("dataset"),
) -> None:
    db = TileDatabase(output / "metadata" / "tiles.sqlite3")
    try:
        cur = db.conn.execute("UPDATE tiles SET status='pending' WHERE status=?", (status,))
        db.conn.commit()
        console.print(f"Marked {cur.rowcount:,} {status} tile(s) pending.")
    finally:
        db.close()


@app.command()
def verify(
    output: Path = Path("dataset"),
    repair_state: bool = False,
    delete_corrupt: bool = False,
    mark_for_redownload: bool = False,
    rehash: bool = False,
) -> None:
    db = TileDatabase(output / "metadata" / "tiles.sqlite3")
    try:
        report = verify_dataset(
            db,
            output,
            repair_state=repair_state,
            delete_corrupt=delete_corrupt,
            mark_for_redownload=mark_for_redownload,
            rehash=rehash,
        )
        console.print(report)
    finally:
        db.close()


@app.command("manifest")
def manifest_cmd(
    lake: LakeOpt = None,
    zoom: int = 16,
    output: Path = Path("dataset"),
) -> None:
    config = ScraperConfig(output=output, zoom=zoom)
    selected = lake or ["all"]
    db = TileDatabase(config.db_path)
    try:
        manifest = generate_manifest(db, config, selected)
        console.print(
            f"Wrote manifest for {manifest['completed_count']:,} completed/skipped tiles."
        )
    finally:
        db.close()


@app.command("export-mbtiles")
def export_mbtiles(
    output: Path = Path("dataset"),
    mbtiles: Path = Path("great_lakes.mbtiles"),
    name: str = "Great Lakes Tiles",
) -> None:
    db = TileDatabase(output / "metadata" / "tiles.sqlite3")
    try:
        count = export_mbtiles_file(db, output, mbtiles, name)
        console.print(f"Exported {count:,} tiles to {mbtiles}.")
    finally:
        db.close()


@app.command()
def serve(output: Path = Path("dataset"), host: str = "127.0.0.1", port: int = 8080) -> None:
    from .local_server import serve as serve_dataset

    serve_dataset(output, host, port)
