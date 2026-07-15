from __future__ import annotations

from great_lakes_scraper.config import URL_TEMPLATE
from great_lakes_scraper.database import TileDatabase
from great_lakes_scraper.ranges import PlannedTile, TileCoord


def test_database_uniqueness_and_resume(tmp_path) -> None:  # type: ignore[no-untyped-def]
    db = TileDatabase(tmp_path / "tiles.sqlite3")
    tile = PlannedTile(TileCoord(16, 1, 2), ("a",))
    try:
        db.upsert_planned([tile, tile], URL_TEMPLATE)
        assert db.summary()["total"] == 1
        row = db.claim_tile()
        assert row is not None
        assert row["status"] == "downloading"
        assert db.reset_stale_downloading() == 1
        assert db.get(TileCoord(16, 1, 2))["status"] == "pending"
    finally:
        db.close()
