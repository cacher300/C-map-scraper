# Great Lakes Tile Scraper

A resumable command-line dataset builder for archiving Great Lakes XYZ JPEG tiles at zoom 16 from:

```text
https://tiles.c-map.com/wmts/cmt_noaa_hrb_shaded_relief/webmercator/{z}/{x}/{y}.jpeg
```

Before running any scrape, the operator must confirm that automated downloading, bulk storage, and later use of these tiles are permitted under the tile provider's terms, licensing, and applicable access rules. This project does not include authentication bypasses, anti-bot circumvention, proxy rotation, CAPTCHA bypassing, evasive header spoofing, or attempts to defeat access controls.

## Dataset Format

Tiles are stored as standard XYZ files:

```text
dataset/
  tiles/16/{x}/{y}.jpeg
  metadata/tiles.sqlite3
  metadata/manifest.json
  metadata/manifest.jsonl
  metadata/failed.jsonl
  logs/scraper.log
```

The individual tiles are preserved so the dataset can be loaded by mapping software, exported to MBTiles, served locally, or processed programmatically.

## Install

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

## Plan and Dry Run

Planning performs no network requests:

```bash
python -m great_lakes_scraper plan --lake all
```

Dry run initializes state but downloads nothing:

```bash
python -m great_lakes_scraper scrape --lake all --output dataset --dry-run --limit 10
```

## Small Test

Use an explicit limit for a tiny opt-in integration run:

```bash
python -m great_lakes_scraper scrape --lake lake_erie --limit 2 --concurrency 1 --requests-per-second 0.5
```

Unit tests mock HTTP responses and do not perform real bulk downloads.

## Full Scrape

```bash
python -m great_lakes_scraper scrape --lake all --zoom 16 --output dataset --concurrency 4 --requests-per-second 2
```

Stop with `Ctrl+C`. Resume with the same command:

```bash
python -m great_lakes_scraper scrape --lake all --zoom 16 --output dataset --concurrency 4 --requests-per-second 2
```

The scraper skips valid existing files, resets stale `downloading` rows, repairs invalid completed state during startup, and writes downloads to `.part` files before atomic replacement.

## Failures and Status

```bash
python -m great_lakes_scraper status --output dataset
python -m great_lakes_scraper retry --status failed --output dataset
```

Detailed logs are in `dataset/logs/scraper.log`; machine-readable failures are in `dataset/metadata/failed.jsonl`.

## Verify

```bash
python -m great_lakes_scraper verify --output dataset
python -m great_lakes_scraper verify --output dataset --repair-state --rehash
python -m great_lakes_scraper verify --output dataset --delete-corrupt --mark-for-redownload
```

Verification checks missing files, empty files, invalid JPEGs, hash mismatches, completed rows without files, and abandoned `.part` files. It does not redownload during normal verification.

## Manifest

```bash
python -m great_lakes_scraper manifest --lake all --output dataset
```

`manifest.jsonl` contains one line per valid tile with `z`, `x`, `y`, relative path, byte count, and SHA-256. `manifest.json` contains dataset summary metadata and configuration.

## MBTiles Export

```bash
python -m great_lakes_scraper export-mbtiles --output dataset --mbtiles great_lakes.mbtiles
```

MBTiles rows use TMS Y indexing:

```text
y_tms = 2^z - 1 - y_xyz
```

The original XYZ dataset is not deleted.

## Local Tile Server

```bash
python -m great_lakes_scraper serve --output dataset --host 127.0.0.1 --port 8080
```

Tiles are served from local disk only at:

```text
http://127.0.0.1:8080/tiles/{z}/{x}/{y}.jpeg
```

Missing tiles are not proxied to the source provider. CORS is enabled for local mapping clients.

Leaflet example:

```javascript
L.tileLayer(
  "http://127.0.0.1:8080/tiles/{z}/{x}/{y}.jpeg",
  {
    minZoom: 16,
    maxZoom: 16,
    noWrap: true
  }
).addTo(map);
```

## GeoJSON Water Filtering

Optional filtering limits rectangular lake ranges to tiles whose geographic bounds intersect EPSG:4326 `Polygon`, `MultiPolygon`, `Feature`, or `FeatureCollection` geometry:

```bash
python -m great_lakes_scraper scrape --lake all --geojson great_lakes_boundaries.geojson
```

## Expected Scale

The supplied rectangular ranges cover millions of coordinates. Run `plan` on the target disk before scraping to see the exact calculated raw count, deduplicated unique count, overlap count, storage estimates at 20 KB, 50 KB, and 100 KB per tile, and available free space.
