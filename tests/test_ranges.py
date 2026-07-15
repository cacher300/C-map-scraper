from __future__ import annotations

from great_lakes_scraper.ranges import LAKES, iter_lake_coords, plan_tiles, raw_count


def test_inclusive_range_boundaries() -> None:
    coords = list(
        iter_lake_coords("lake_erie", start_x=17549, end_x=17549, start_y=24093, end_y=24094)
    )
    assert [(c.x, c.y) for c in coords] == [(17549, 24093), (17549, 24094)]


def test_overlap_deduplication() -> None:
    planned = plan_tiles(
        ["lake_superior", "lake_huron"], start_x=17312, end_x=17421, start_y=23209, end_y=23209
    )
    assert len(planned) == 110
    assert all(set(tile.lake_names) == {"lake_huron", "lake_superior"} for tile in planned)


def test_counts_are_calculated() -> None:
    assert raw_count(["lake_ontario"]) == (
        LAKES["lake_ontario"]["x_max"] - LAKES["lake_ontario"]["x_min"] + 1
    ) * (LAKES["lake_ontario"]["y_max"] - LAKES["lake_ontario"]["y_min"] + 1)
