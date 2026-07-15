from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from great_lakes_scraper.config import URL_TEMPLATE, ScraperConfig
from great_lakes_scraper.database import TileDatabase
from great_lakes_scraper.ranges import PlannedTile, TileCoord
from great_lakes_scraper.scraper import Scraper, retry_after_seconds, tile_path


@pytest.mark.asyncio()
@respx.mock
async def test_scraper_downloads_valid_tile(tmp_path, jpeg_bytes: bytes) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path, concurrency=1, requests_per_second=1000, timeout=1)
    coord = TileCoord(16, 1, 2)
    url = URL_TEMPLATE.format(z=16, x=1, y=2)
    respx.get(url).mock(
        return_value=httpx.Response(200, content=jpeg_bytes, headers={"content-type": "image/jpeg"})
    )
    db = TileDatabase(config.db_path)
    try:
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        await Scraper(config, db).run()
        assert tile_path(tmp_path, coord).exists()
        assert db.get(coord)["status"] == "completed"
    finally:
        db.close()


@pytest.mark.asyncio()
@respx.mock
async def test_404_and_403_are_terminal(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path, concurrency=1, requests_per_second=1000, timeout=1)
    coords = [TileCoord(16, 1, 2), TileCoord(16, 1, 3)]
    respx.get(URL_TEMPLATE.format(z=16, x=1, y=2)).mock(return_value=httpx.Response(404))
    respx.get(URL_TEMPLATE.format(z=16, x=1, y=3)).mock(return_value=httpx.Response(403))
    db = TileDatabase(config.db_path)
    try:
        db.upsert_planned([PlannedTile(c, ("lake_erie",)) for c in coords], URL_TEMPLATE)
        await Scraper(config, db).run()
        assert db.get(coords[0])["status"] == "not_found"
        assert db.get(coords[1])["status"] == "forbidden"
    finally:
        db.close()


@pytest.mark.asyncio()
@respx.mock
async def test_500_retries_then_succeeds(tmp_path, jpeg_bytes: bytes) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path, concurrency=1, requests_per_second=1000, timeout=1)
    coord = TileCoord(16, 1, 2)
    route = respx.get(URL_TEMPLATE.format(z=16, x=1, y=2)).mock(
        side_effect=[httpx.Response(500), httpx.Response(200, content=jpeg_bytes)]
    )
    db = TileDatabase(config.db_path)
    try:
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        scraper = Scraper(config, db)
        scraper.backoff = lambda attempt: 0  # type: ignore[method-assign]
        await scraper.run()
        assert route.call_count == 2
        assert db.get(coord)["status"] == "completed"
    finally:
        db.close()


@pytest.mark.asyncio()
@respx.mock
async def test_invalid_html_marks_invalid(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(
        output=tmp_path, concurrency=1, requests_per_second=1000, timeout=1, max_attempts=1
    )
    coord = TileCoord(16, 1, 2)
    respx.get(URL_TEMPLATE.format(z=16, x=1, y=2)).mock(
        return_value=httpx.Response(200, content=b"<html>err</html>")
    )
    db = TileDatabase(config.db_path)
    try:
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        await Scraper(config, db).run()
        assert db.get(coord)["status"] == "invalid"
    finally:
        db.close()


def test_retry_after_header() -> None:
    assert retry_after_seconds("3") == 3


@pytest.mark.asyncio()
async def test_atomic_part_replacement(tmp_path, jpeg_bytes: bytes) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path)
    db = TileDatabase(config.db_path)
    try:
        coord = TileCoord(16, 1, 2)
        path = tile_path(tmp_path, coord)
        await Scraper(config, db).atomic_write(path, jpeg_bytes)
        assert path.exists()
        assert not path.with_suffix(path.suffix + ".part").exists()
    finally:
        db.close()


@pytest.mark.asyncio()
@respx.mock
async def test_timeout_eventually_fails(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(
        output=tmp_path, concurrency=1, requests_per_second=1000, timeout=1, max_attempts=1
    )
    coord = TileCoord(16, 1, 2)
    respx.get(URL_TEMPLATE.format(z=16, x=1, y=2)).mock(
        side_effect=httpx.TimeoutException("timeout")
    )
    db = TileDatabase(config.db_path)
    try:
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        await Scraper(config, db).run()
        assert db.get(coord)["status"] == "failed"
    finally:
        db.close()


def test_graceful_stop_event(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path)
    db = TileDatabase(config.db_path)
    try:
        scraper = Scraper(config, db)
        scraper.stop_event.set()
        asyncio.run(scraper.worker(httpx.AsyncClient()))
    finally:
        db.close()
