from __future__ import annotations

import json
from pathlib import Path

from shapely.geometry import box, shape
from shapely.prepared import prep

from .ranges import PlannedTile
from .xyz import tile_bounds


def filter_tiles_with_geojson(tiles: list[PlannedTile], geojson_path: Path) -> list[PlannedTile]:
    data = json.loads(geojson_path.read_text(encoding="utf-8"))
    geometries = []
    if data.get("type") == "FeatureCollection":
        geometries = [shape(feature["geometry"]) for feature in data.get("features", [])]
    elif data.get("type") == "Feature":
        geometries = [shape(data["geometry"])]
    else:
        geometries = [shape(data)]
    prepared = [prep(geom) for geom in geometries if geom.geom_type in {"Polygon", "MultiPolygon"}]
    if not prepared:
        return []
    filtered: list[PlannedTile] = []
    for tile in tiles:
        west, south, east, north = tile_bounds(tile.coord.x, tile.coord.y, tile.coord.z)
        tile_poly = box(west, south, east, north)
        if any(geom.intersects(tile_poly) for geom in prepared):
            filtered.append(tile)
    return filtered
