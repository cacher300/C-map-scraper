from __future__ import annotations

import asyncio
import json
import logging
import random
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
from rich.progress import BarColumn, Progress, TaskProgressColumn, TextColumn, TimeElapsedColumn

from .config import ScraperConfig
from .database import TileDatabase
from .ranges import TileCoord
from .rate_limiter import RateLimiter
from .validation import validate_jpeg_bytes, validate_jpeg_file

LOGGER = logging.getLogger(__name__)


def tile_path(output: Path, coord: TileCoord) -> Path:
    return output / "tiles" / str(coord.z) / str(coord.x) / f"{coord.y}.jpeg"


def relative_tile_path(coord: TileCoord) -> str:
    return f"tiles/{coord.z}/{coord.x}/{coord.y}.jpeg"


def retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(float(value), 0.0)
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        import time

        return max(dt.timestamp() - time.time(), 0.0)


def classify_permanent_status(status_code: int) -> str | None:
    if status_code == 404:
        return "not_found"
    if status_code in {401, 403}:
        return "forbidden"
    if 400 <= status_code < 500 and status_code != 429:
        return "failed"
    return None


class Scraper:
    def __init__(self, config: ScraperConfig, db: TileDatabase) -> None:
        self.config = config
        self.db = db
        self.rate_limiter = RateLimiter(config.requests_per_second)
        self.stop_event = asyncio.Event()

    def cleanup_part_files(self) -> int:
        count = 0
        if not self.config.tiles_dir.exists():
            return 0
        for part in self.config.tiles_dir.rglob("*.part"):
            part.unlink(missing_ok=True)
            count += 1
        return count

    def sync_existing_files(self) -> int:
        synced = 0
        for row in self.db.rows():
            coord = TileCoord(row["z"], row["x"], row["y"])
            path = tile_path(self.config.output, coord)
            if path.exists():
                result = validate_jpeg_file(path)
                if result.ok and result.sha256:
                    self.db.update_result(
                        coord,
                        "skipped",
                        byte_count=result.byte_count,
                        sha256=result.sha256,
                        local_path=relative_tile_path(coord),
                    )
                    synced += 1
                elif row["status"] in {"completed", "skipped"}:
                    self.db.update_result(coord, "invalid", last_error=result.error)
        return synced

    async def run(self) -> None:
        limits = httpx.Limits(max_connections=self.config.concurrency * 2)
        async with httpx.AsyncClient(
            headers=self.config.headers,
            timeout=self.config.timeout,
            limits=limits,
            follow_redirects=True,
        ) as client:
            workers = [
                asyncio.create_task(self.worker(client)) for _ in range(self.config.concurrency)
            ]
            monitor = asyncio.create_task(self.progress_monitor())
            try:
                await asyncio.gather(*workers)
            except KeyboardInterrupt:
                self.stop_event.set()
                await asyncio.gather(*workers, return_exceptions=True)
            finally:
                monitor.cancel()
                await asyncio.gather(monitor, return_exceptions=True)

    async def progress_monitor(self) -> None:
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
        ) as progress:
            total = int(self.db.summary()["total"])
            task_id = progress.add_task("starting", total=total)
            while not self.stop_event.is_set():
                summary = self.db.summary()
                by_status = summary["by_status"]
                completed = by_status.get("completed", 0)
                skipped = by_status.get("skipped", 0)
                unavailable = by_status.get("not_found", 0) + by_status.get("forbidden", 0)
                failed = by_status.get("failed", 0) + by_status.get("invalid", 0)
                done = completed + skipped + unavailable + failed
                progress.update(
                    task_id,
                    completed=done,
                    description=(
                        f"completed={completed:,} skipped={skipped:,} "
                        f"unavailable={unavailable:,} failed={failed:,} "
                        f"bytes={int(summary['total_bytes']):,}"
                    ),
                )
                if done >= total:
                    return
                await asyncio.sleep(1.0)

    async def worker(self, client: httpx.AsyncClient) -> None:
        while not self.stop_event.is_set():
            row = self.db.claim_tile(overwrite=self.config.overwrite)
            if row is None:
                return
            coord = TileCoord(row["z"], row["x"], row["y"])
            path = tile_path(self.config.output, coord)
            if not self.config.overwrite and path.exists():
                result = validate_jpeg_file(path)
                if result.ok and result.sha256:
                    self.db.update_result(
                        coord,
                        "skipped",
                        byte_count=result.byte_count,
                        sha256=result.sha256,
                        local_path=relative_tile_path(coord),
                    )
                    continue
            if self.config.dry_run:
                self.db.update_result(coord, "pending", last_error="dry run")
                continue
            await self.download_one(client, coord, row["source_url"], path)

    async def download_one(
        self, client: httpx.AsyncClient, coord: TileCoord, url: str, path: Path
    ) -> None:
        last_error = None
        for attempt in range(1, self.config.max_attempts + 1):
            await self.rate_limiter.wait()
            try:
                response = await client.get(url)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = str(exc)
                await self.sleep_backoff(attempt)
                continue
            content_type = response.headers.get("content-type")
            permanent = classify_permanent_status(response.status_code)
            if permanent:
                self.db.update_result(
                    coord,
                    permanent,
                    http_status=response.status_code,
                    content_type=content_type,
                    last_error=response.reason_phrase,
                )
                self.write_failure(coord, permanent, response.status_code, response.reason_phrase)
                return
            if response.status_code == 429 or 500 <= response.status_code <= 599:
                last_error = f"HTTP {response.status_code}"
                delay = retry_after_seconds(response.headers.get("retry-after"))
                await asyncio.sleep(delay if delay is not None else self.backoff(attempt))
                continue
            if not response.is_success:
                self.db.update_result(
                    coord,
                    "failed",
                    http_status=response.status_code,
                    content_type=content_type,
                    last_error=response.reason_phrase,
                )
                self.write_failure(coord, "failed", response.status_code, response.reason_phrase)
                return
            result = validate_jpeg_bytes(response.content)
            if not result.ok or result.sha256 is None:
                last_error = result.error
                if attempt < self.config.max_attempts:
                    await self.sleep_backoff(attempt)
                    continue
                self.db.update_result(
                    coord,
                    "invalid",
                    http_status=response.status_code,
                    content_type=content_type,
                    byte_count=result.byte_count,
                    last_error=result.error,
                )
                self.write_failure(
                    coord, "invalid", response.status_code, result.error or "invalid"
                )
                return
            await self.atomic_write(path, response.content)
            self.db.update_result(
                coord,
                "completed",
                http_status=response.status_code,
                content_type=content_type,
                byte_count=result.byte_count,
                sha256=result.sha256,
                local_path=relative_tile_path(coord),
            )
            return
        self.db.update_result(coord, "failed", last_error=last_error)
        self.write_failure(coord, "failed", None, last_error or "max attempts exceeded")

    async def atomic_write(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        with tmp.open("wb") as fh:
            fh.write(data)
            fh.flush()
        tmp.replace(path)

    def backoff(self, attempt: int) -> float:
        return float(min(60.0, (2 ** (attempt - 1)) + random.uniform(0, 0.5)))

    async def sleep_backoff(self, attempt: int) -> None:
        await asyncio.sleep(self.backoff(attempt))

    def write_failure(
        self, coord: TileCoord, status: str, http_status: int | None, error: str
    ) -> None:
        self.config.metadata_dir.mkdir(parents=True, exist_ok=True)
        line = json.dumps(
            {
                "z": coord.z,
                "x": coord.x,
                "y": coord.y,
                "status": status,
                "http_status": http_status,
                "error": error,
            },
            separators=(",", ":"),
        )
        with (self.config.metadata_dir / "failed.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
