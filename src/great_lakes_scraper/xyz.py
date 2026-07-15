from __future__ import annotations

import math


def tile_x_to_lon(x: int, z: int) -> float:
    return float(x / (2**z) * 360.0 - 180.0)


def tile_y_to_lat(y: int, z: int) -> float:
    n = math.pi - 2.0 * math.pi * y / (2**z)
    return math.degrees(math.atan(math.sinh(n)))


def tile_bounds(x: int, y: int, z: int) -> tuple[float, float, float, float]:
    west = tile_x_to_lon(x, z)
    east = tile_x_to_lon(x + 1, z)
    north = tile_y_to_lat(y, z)
    south = tile_y_to_lat(y + 1, z)
    return west, south, east, north


def xyz_to_tms_y(y: int, z: int) -> int:
    return int(2**z - 1 - y)
