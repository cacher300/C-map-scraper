from __future__ import annotations

import json

from great_lakes_scraper.config import URL_TEMPLATE, ScraperConfig
from great_lakes_scraper.database import TileDatabase
from great_lakes_scraper.manifest import generate_manifest
from great_lakes_scraper.ranges import PlannedTile, TileCoord


def test_manifest_generation(tmp_path) -> None:  # type: ignore[no-untyped-def]
    config = ScraperConfig(output=tmp_path)
    db = TileDatabase(config.db_path)
    try:
        coord = TileCoord(16, 1, 2)
        db.upsert_planned([PlannedTile(coord, ("lake_erie",))], URL_TEMPLATE)
        db.update_result(
            coord, "completed", byte_count=3, sha256="abc", local_path="tiles/16/1/2.jpeg"
        )
        manifest = generate_manifest(db, config, ["lake_erie"])
        assert manifest["completed_count"] == 1
        line = (tmp_path / "metadata" / "manifest.jsonl").read_text(encoding="utf-8")
        assert json.loads(line)["sha256"] == "abc"
    finally:
        db.close()
