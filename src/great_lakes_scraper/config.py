from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

URL_TEMPLATE = (
    "https://tiles.c-map.com/wmts/cmt_noaa_hrb_shaded_relief/webmercator/{z}/{x}/{y}.jpeg"
)

DEFAULT_HEADERS = {
    "Referer": "https://www.c-map.com/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/150.0.0.0 Safari/537.36"
    ),
    "DNT": "1",
}


@dataclass(slots=True)
class ScraperConfig:
    output: Path = Path("dataset")
    zoom: int = 16
    concurrency: int = 4
    requests_per_second: float = 2.0
    timeout: float = 30.0
    max_attempts: int = 5
    overwrite: bool = False
    dry_run: bool = False
    headers: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HEADERS))
    url_template: str = URL_TEMPLATE

    @property
    def tiles_dir(self) -> Path:
        return self.output / "tiles"

    @property
    def metadata_dir(self) -> Path:
        return self.output / "metadata"

    @property
    def logs_dir(self) -> Path:
        return self.output / "logs"

    @property
    def db_path(self) -> Path:
        return self.metadata_dir / "tiles.sqlite3"
