from __future__ import annotations

import sqlite3

from great_lakes_scraper.config import URL_TEMPLATE, ScraperConfig
from great_lakes_scraper.database import TileDatabase
from great_lakes_scraper.mbtiles import export_mbtiles
from great_lakes_scraper.ranges import PlannedTile, TileCoord
from great_lakes_scraper.scraper import tile_path


def test_mbtiles_export(tmp_path, jpeg_bytes: bytes) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path)
    db = TileDatabase(config.db_path)
    try:
        coord = TileCoord(16, 18318, 24028)
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        path = tile_path(tmp_path, coord)
        path.parent.mkdir(parents=True)
        path.write_bytes(jpeg_bytes)
        db.update_result(
            coord,
            "completed",
            byte_count=len(jpeg_bytes),
            sha256="abc",
            local_path="tiles/16/18318/24028.jpeg",
        )
        out = tmp_path / "out.mbtiles"
        assert export_mbtiles(db, tmp_path, out) == 1
        conn = sqlite3.connect(out)
        try:
            assert conn.execute("SELECT COUNT(*) FROM tiles").fetchone()[0] == 1
        finally:
            conn.close()
    finally:
        db.close()
