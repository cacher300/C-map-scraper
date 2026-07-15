from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .database import TileDatabase
from .ranges import TileCoord
from .scraper import relative_tile_path, tile_path
from .validation import validate_jpeg_file


@dataclass(slots=True)
class VerificationReport:
    checked: int = 0
    missing_files: list[str] = field(default_factory=list)
    empty_files: list[str] = field(default_factory=list)
    invalid_files: list[str] = field(default_factory=list)
    hash_mismatches: list[str] = field(default_factory=list)
    abandoned_parts: list[str] = field(default_factory=list)
    repaired: int = 0

    @property
    def ok(self) -> bool:
        return not (
            self.missing_files
            or self.empty_files
            or self.invalid_files
            or self.hash_mismatches
            or self.abandoned_parts
        )


def verify_dataset(
    db: TileDatabase,
    output: Path,
    *,
    repair_state: bool = False,
    delete_corrupt: bool = False,
    mark_for_redownload: bool = False,
    rehash: bool = False,
) -> VerificationReport:
    report = VerificationReport()
    for part in (output / "tiles").rglob("*.part") if (output / "tiles").exists() else []:
        report.abandoned_parts.append(str(part))
        if delete_corrupt:
            part.unlink(missing_ok=True)
            report.repaired += 1
    for row in db.rows():
        coord = TileCoord(row["z"], row["x"], row["y"])
        report.checked += 1
        if row["status"] not in {"completed", "skipped"}:
            continue
        path = tile_path(output, coord)
        result = validate_jpeg_file(path)
        if not path.exists():
            report.missing_files.append(str(path))
            if repair_state or mark_for_redownload:
                db.update_result(coord, "pending", last_error="missing file")
                report.repaired += 1
            continue
        if result.byte_count == 0:
            report.empty_files.append(str(path))
        if not result.ok or result.sha256 is None:
            report.invalid_files.append(str(path))
            if delete_corrupt:
                path.unlink(missing_ok=True)
            if repair_state or mark_for_redownload:
                db.update_result(coord, "pending", last_error=result.error)
                report.repaired += 1
            continue
        if row["sha256"] and row["sha256"] != result.sha256:
            report.hash_mismatches.append(str(path))
        if rehash or repair_state:
            db.update_result(
                coord,
                row["status"],
                byte_count=result.byte_count,
                sha256=result.sha256,
                local_path=relative_tile_path(coord),
            )
            report.repaired += 1
    return report
