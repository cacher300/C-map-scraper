from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__
from .config import ScraperConfig
from .database import TileDatabase
from .planner import lake_ranges


def generate_manifest(
    db: TileDatabase,
    config: ScraperConfig,
    lakes: list[str],
    polygon_filter_used: bool = False,
) -> dict[str, Any]:
    config.metadata_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = config.metadata_dir / "manifest.jsonl"
    completed = db.rows(["completed", "skipped"])
    total_bytes = 0
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for row in completed:
            if row["sha256"] is None or row["local_path"] is None:
                continue
            total_bytes += int(row["byte_count"] or 0)
            fh.write(
                json.dumps(
                    {
                        "z": row["z"],
                        "x": row["x"],
                        "y": row["y"],
                        "path": row["local_path"],
                        "bytes": row["byte_count"],
                        "sha256": row["sha256"],
                    },
                    separators=(",", ":"),
                )
                + "\n"
            )
    summary = db.summary()
    by_status = summary["by_status"]
    manifest = {
        "dataset_created_at": datetime.now(UTC).isoformat(),
        "url_template": config.url_template,
        "zoom": config.zoom,
        "lake_ranges": lake_ranges(lakes),
        "unique_tile_count": summary["total"],
        "completed_count": by_status.get("completed", 0) + by_status.get("skipped", 0),
        "unavailable_count": by_status.get("not_found", 0) + by_status.get("forbidden", 0),
        "failed_count": by_status.get("failed", 0) + by_status.get("invalid", 0),
        "total_bytes": total_bytes,
        "scraper_version": __version__,
        "configuration": {
            "concurrency": config.concurrency,
            "requests_per_second": config.requests_per_second,
            "timeout": config.timeout,
            "max_attempts": config.max_attempts,
            "output": str(config.output),
        },
        "polygon_filter_used": polygon_filter_used,
        "line_manifest": str(Path("metadata") / "manifest.jsonl"),
    }
    (config.metadata_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return manifest
