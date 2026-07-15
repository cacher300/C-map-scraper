from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .ranges import LAKES, normalize_lakes, plan_tiles, raw_count


@dataclass(frozen=True, slots=True)
class PlanSummary:
    lakes: list[str]
    zoom: int
    raw_count: int
    unique_count: int
    overlap_count: int
    free_bytes: int
    estimates: dict[str, int]


def build_plan_summary(
    lakes: list[str] | None,
    zoom: int,
    output: Path,
    limit: int | None = None,
    start_x: int | None = None,
    end_x: int | None = None,
    start_y: int | None = None,
    end_y: int | None = None,
) -> PlanSummary:
    selected = normalize_lakes(lakes)
    planned = plan_tiles(selected, zoom, limit, start_x, end_x, start_y, end_y)
    raw = (
        raw_count(selected)
        if all(v is None for v in (start_x, end_x, start_y, end_y))
        else len(planned)
    )
    free = shutil.disk_usage(output.resolve().anchor or ".").free
    estimates = {
        "20 KB": len(planned) * 20_000,
        "50 KB": len(planned) * 50_000,
        "100 KB": len(planned) * 100_000,
    }
    return PlanSummary(
        selected, zoom, raw, len(planned), max(raw - len(planned), 0), free, estimates
    )


def lake_ranges(selected: list[str]) -> dict[str, dict[str, int]]:
    return {lake: LAKES[lake] for lake in selected}


def human_bytes(value: int) -> str:
    decimal_units = ["B", "KB", "MB", "GB", "TB"]
    binary_units = ["B", "KiB", "MiB", "GiB", "TiB"]
    dec = float(value)
    dec_unit = 0
    while dec >= 1000 and dec_unit < len(decimal_units) - 1:
        dec /= 1000
        dec_unit += 1
    binv = float(value)
    bin_unit = 0
    while binv >= 1024 and bin_unit < len(binary_units) - 1:
        binv /= 1024
        bin_unit += 1
    return f"{dec:.2f} {decimal_units[dec_unit]} / {binv:.2f} {binary_units[bin_unit]}"
