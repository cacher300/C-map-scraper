from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

DEFAULT_ZOOM = 16

LAKES: dict[str, dict[str, int]] = {
    "lake_superior": {"x_min": 15983, "x_max": 17421, "y_min": 22478, "y_max": 23209},
    "lake_michigan": {"x_min": 16729, "x_max": 17348, "y_min": 23288, "y_max": 24425},
    "lake_huron": {"x_min": 17312, "x_max": 18295, "y_min": 23209, "y_max": 24081},
    "lake_erie": {"x_min": 17549, "x_max": 18422, "y_min": 24093, "y_max": 24486},
    "lake_ontario": {"x_min": 18222, "x_max": 18932, "y_min": 23766, "y_max": 24043},
}


@dataclass(frozen=True, slots=True)
class TileCoord:
    z: int
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class PlannedTile:
    coord: TileCoord
    lake_names: tuple[str, ...]


def normalize_lakes(lakes: Iterable[str] | None) -> list[str]:
    selected = list(lakes or ["all"])
    if not selected or "all" in selected:
        return list(LAKES)
    unknown = sorted(set(selected) - set(LAKES))
    if unknown:
        raise ValueError(f"unknown lake(s): {', '.join(unknown)}")
    return selected


def range_count(lake: str) -> int:
    r = LAKES[lake]
    return (r["x_max"] - r["x_min"] + 1) * (r["y_max"] - r["y_min"] + 1)


def raw_count(lakes: Iterable[str]) -> int:
    return sum(range_count(lake) for lake in lakes)


def iter_lake_coords(
    lake: str,
    z: int = DEFAULT_ZOOM,
    start_x: int | None = None,
    end_x: int | None = None,
    start_y: int | None = None,
    end_y: int | None = None,
) -> Iterable[TileCoord]:
    r = LAKES[lake]
    x_min = max(r["x_min"], start_x) if start_x is not None else r["x_min"]
    x_max = min(r["x_max"], end_x) if end_x is not None else r["x_max"]
    y_min = max(r["y_min"], start_y) if start_y is not None else r["y_min"]
    y_max = min(r["y_max"], end_y) if end_y is not None else r["y_max"]
    if x_min > x_max or y_min > y_max:
        return
    for x in range(x_min, x_max + 1):
        for y in range(y_min, y_max + 1):
            yield TileCoord(z, x, y)


def plan_tiles(
    lakes: Iterable[str] | None = None,
    z: int = DEFAULT_ZOOM,
    limit: int | None = None,
    start_x: int | None = None,
    end_x: int | None = None,
    start_y: int | None = None,
    end_y: int | None = None,
) -> list[PlannedTile]:
    selected = normalize_lakes(lakes)
    memberships: dict[TileCoord, set[str]] = {}
    for lake in selected:
        for coord in iter_lake_coords(lake, z, start_x, end_x, start_y, end_y):
            memberships.setdefault(coord, set()).add(lake)
    planned = [
        PlannedTile(coord, tuple(sorted(names)))
        for coord, names in sorted(memberships.items(), key=lambda item: (item[0].x, item[0].y))
    ]
    return planned[:limit] if limit is not None else planned
