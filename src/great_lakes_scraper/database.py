from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from .ranges import PlannedTile, TileCoord

TERMINAL_UNAVAILABLE = {"not_found", "forbidden"}
RETRYABLE_STATUSES = {"pending", "failed", "invalid"}


def utcnow() -> str:
    return datetime.now(UTC).isoformat()


class TileDatabase:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.create_schema()

    def close(self) -> None:
        self.conn.close()

    def create_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tiles (
                z INTEGER NOT NULL,
                x INTEGER NOT NULL,
                y INTEGER NOT NULL,
                source_url TEXT NOT NULL,
                lake_names TEXT NOT NULL,
                status TEXT NOT NULL,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                http_status INTEGER,
                content_type TEXT,
                byte_count INTEGER,
                sha256 TEXT,
                local_path TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                last_attempted_at TEXT,
                completed_at TEXT,
                PRIMARY KEY (z, x, y)
            )
            """
        )
        self.conn.commit()

    def reset_stale_downloading(self) -> int:
        cur = self.conn.execute(
            "UPDATE tiles SET status='pending', last_error='stale downloading reset' "
            "WHERE status='downloading'"
        )
        self.conn.commit()
        return cur.rowcount

    def upsert_planned(self, planned: Iterable[PlannedTile], url_template: str) -> int:
        count = 0
        now = utcnow()
        for tile in planned:
            url = url_template.format(z=tile.coord.z, x=tile.coord.x, y=tile.coord.y)
            self.conn.execute(
                """
                INSERT INTO tiles
                (z, x, y, source_url, lake_names, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
                ON CONFLICT(z, x, y) DO UPDATE SET
                    source_url=excluded.source_url,
                    lake_names=excluded.lake_names
                """,
                (tile.coord.z, tile.coord.x, tile.coord.y, url, json.dumps(tile.lake_names), now),
            )
            count += 1
        self.conn.commit()
        return count

    def claim_tile(self, overwrite: bool = False) -> sqlite3.Row | None:
        statuses = ("pending", "failed", "invalid") if overwrite else ("pending",)
        placeholders = ",".join("?" for _ in statuses)
        row = self.conn.execute(
            f"""
            SELECT * FROM tiles
            WHERE status IN ({placeholders})
            ORDER BY x, y
            LIMIT 1
            """,
            statuses,
        ).fetchone()
        if row is None:
            return None
        self.conn.execute(
            "UPDATE tiles SET status='downloading', attempt_count=attempt_count+1, "
            "last_attempted_at=? WHERE z=? AND x=? AND y=?",
            (utcnow(), row["z"], row["x"], row["y"]),
        )
        self.conn.commit()
        return self.get(TileCoord(row["z"], row["x"], row["y"]))

    def get(self, coord: TileCoord) -> sqlite3.Row:
        row = self.conn.execute(
            "SELECT * FROM tiles WHERE z=? AND x=? AND y=?", (coord.z, coord.x, coord.y)
        ).fetchone()
        if row is None:
            raise KeyError(coord)
        return cast(sqlite3.Row, row)

    def update_result(
        self,
        coord: TileCoord,
        status: str,
        *,
        http_status: int | None = None,
        content_type: str | None = None,
        byte_count: int | None = None,
        sha256: str | None = None,
        local_path: str | None = None,
        last_error: str | None = None,
    ) -> None:
        completed_at = utcnow() if status in {"completed", "skipped"} else None
        self.conn.execute(
            """
            UPDATE tiles SET status=?, http_status=?, content_type=?, byte_count=?,
                sha256=?, local_path=?, last_error=?, completed_at=COALESCE(?, completed_at)
            WHERE z=? AND x=? AND y=?
            """,
            (
                status,
                http_status,
                content_type,
                byte_count,
                sha256,
                local_path,
                last_error,
                completed_at,
                coord.z,
                coord.x,
                coord.y,
            ),
        )
        self.conn.commit()

    def rows(self, statuses: Iterable[str] | None = None) -> list[sqlite3.Row]:
        if statuses is None:
            return list(self.conn.execute("SELECT * FROM tiles ORDER BY z, x, y"))
        status_list = list(statuses)
        placeholders = ",".join("?" for _ in status_list)
        return list(
            self.conn.execute(
                f"SELECT * FROM tiles WHERE status IN ({placeholders}) ORDER BY z, x, y",
                status_list,
            )
        )

    def summary(self) -> dict[str, Any]:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) AS count, COALESCE(SUM(byte_count),0) AS bytes "
            "FROM tiles GROUP BY status"
        ).fetchall()
        total = self.conn.execute("SELECT COUNT(*) FROM tiles").fetchone()[0]
        return {
            "total": total,
            "by_status": {row["status"]: row["count"] for row in rows},
            "total_bytes": sum(row["bytes"] for row in rows),
        }
