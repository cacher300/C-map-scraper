from __future__ import annotations

import sqlite3
from pathlib import Path

from .database import TileDatabase
from .ranges import TileCoord
from .scraper import tile_path
from .xyz import tile_bounds, xyz_to_tms_y


def export_mbtiles(
    db: TileDatabase, dataset: Path, output: Path, name: str = "Great Lakes Tiles"
) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        output.unlink()
    conn = sqlite3.connect(output)
    conn.execute("CREATE TABLE metadata (name TEXT, value TEXT)")
    conn.execute(
        "CREATE TABLE tiles ("
        "zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB)"
    )
    conn.execute("CREATE UNIQUE INDEX tile_index ON tiles (zoom_level, tile_column, tile_row)")
    rows = db.rows(["completed", "skipped"])
    bounds_values: list[tuple[float, float, float, float]] = []
    inserted = 0
    for row in rows:
        coord = TileCoord(row["z"], row["x"], row["y"])
        path = tile_path(dataset, coord)
        if not path.exists():
            continue
        conn.execute(
            "INSERT INTO tiles VALUES (?, ?, ?, ?)",
            (coord.z, coord.x, xyz_to_tms_y(coord.y, coord.z), path.read_bytes()),
        )
        bounds_values.append(tile_bounds(coord.x, coord.y, coord.z))
        inserted += 1
    if bounds_values:
        west = min(b[0] for b in bounds_values)
        south = min(b[1] for b in bounds_values)
        east = max(b[2] for b in bounds_values)
        north = max(b[3] for b in bounds_values)
        bounds = f"{west},{south},{east},{north}"
        zooms = [row["z"] for row in rows]
        minzoom = maxzoom = str(zooms[0]) if zooms else "16"
    else:
        bounds = ""
        minzoom = maxzoom = "16"
    metadata = {
        "name": name,
        "type": "baselayer",
        "version": "1",
        "description": "Archived Great Lakes XYZ tiles",
        "format": "jpg",
        "bounds": bounds,
        "minzoom": minzoom,
        "maxzoom": maxzoom,
    }
    conn.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
    conn.commit()
    conn.close()
    return inserted
