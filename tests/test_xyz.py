from __future__ import annotations

from great_lakes_scraper.xyz import tile_bounds, tile_x_to_lon, tile_y_to_lat, xyz_to_tms_y


def test_xyz_to_tms() -> None:
    assert xyz_to_tms_y(24028, 16) == 41507


def test_bounds_order() -> None:
    west, south, east, north = tile_bounds(18318, 24028, 16)
    assert west < east
    assert south < north
    assert tile_x_to_lon(0, 1) == -180
    assert tile_y_to_lat(1, 1) == 0
