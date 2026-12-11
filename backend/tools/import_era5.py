from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


CELLS = ("C", "N", "NE", "E", "SE", "S", "SW", "W", "NW")
CITY_CONFIG = {
    "Omsk": {"timezone": "Asia/Omsk"},
    "Kurgan": {"timezone": "Asia/Yekaterinburg"},
}
SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS cities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    timezone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cells (
    city_id TEXT NOT NULL REFERENCES cities(id),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    in_city INTEGER NOT NULL CHECK (in_city IN (0, 1)),
    PRIMARY KEY (city_id, code)
);
CREATE TABLE IF NOT EXISTS import_runs (
    id INTEGER PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    imported_at TEXT NOT NULL,
    UNIQUE (source_sha256, schema_version)
);
CREATE TABLE IF NOT EXISTS observations (
    city_id TEXT NOT NULL,
    cell_code TEXT NOT NULL,
    utc_timestamp TEXT NOT NULL,
    temperature_c REAL NOT NULL,
    import_run_id INTEGER NOT NULL REFERENCES import_runs(id),
    PRIMARY KEY (city_id, cell_code, utc_timestamp),
    FOREIGN KEY (city_id, cell_code) REFERENCES cells(city_id, code)
);
CREATE INDEX IF NOT EXISTS idx_observations_city_time
    ON observations(city_id, utc_timestamp);
"""


def _point_in_ring(longitude: float, latitude: float, ring: list[list[float]]) -> bool:
    inside = False
    previous = ring[-1]
    for current in ring:
        x1, y1 = previous
        x2, y2 = current
        if (y1 > latitude) != (y2 > latitude):
            crossing = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
            if longitude < crossing:
                inside = not inside
        previous = current
    return inside


def _point_in_geometry(longitude: float, latitude: float, geometry: dict) -> bool:
    kind = geometry["type"]
    polygons = (
        [geometry["coordinates"]]
        if kind == "Polygon"
        else geometry["coordinates"]
        if kind == "MultiPolygon"
        else None
    )
    if polygons is None:
        raise ValueError(f"Неподдерживаемый тип геометрии: {kind}")
    for polygon in polygons:
        exterior, *holes = polygon
        if _point_in_ring(longitude, latitude, exterior) and not any(
            _point_in_ring(longitude, latitude, hole) for hole in holes
        ):
            return True
    return False


def _read_inputs(source: Path, sites_path: Path, source_meta_path: Path,
                 boundaries_path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    sites = {site["id"]: site for site in json.loads(sites_path.read_text())}
    source_meta = json.loads(source_meta_path.read_text())
    coordinates = source_meta["1998"]["coordinates"]
    boundaries = json.loads(boundaries_path.read_text())
    cities = []
    cells = []
    for city_id, settings in CITY_CONFIG.items():
        if city_id not in sites:
            raise ValueError(f"В sites.json отсутствует город {city_id}.")
        site = sites[city_id]
        cities.append(
            {"id": city_id, "name": site["name"], "timezone": settings["timezone"]}
        )
        city_coordinates = {
            item["cell"]: item
            for item in coordinates
            if item["site"] == city_id
        }
        if set(city_coordinates) != set(CELLS):
            raise ValueError(f"Для {city_id} нужны координаты всех девяти ячеек.")
        geometry = boundaries[f"{city_id}_city"]["geojson"]
        for cell_code in CELLS:
            point = city_coordinates[cell_code]
            cells.append(
                {
                    "city_id": city_id,
                    "code": cell_code,
                    "name": cell_code,
                    "latitude": point["latitude"],
                    "longitude": point["longitude"],
                    "in_city": _point_in_geometry(
                        point["longitude"], point["latitude"], geometry
                    ),
                }
            )

    observations = []
    with gzip.open(source, "rt", encoding="utf-8", newline="") as input_file:
        reader = csv.DictReader(input_file)
        required = {"utc"} | {
            f"{city_id}_{cell_code}"
            for city_id in CITY_CONFIG
            for cell_code in CELLS
        }
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError("CSV не содержит обязательные поля для обоих городов.")
        for row in reader:
            timestamp = datetime.fromisoformat(row["utc"])
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            timestamp = timestamp.astimezone(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            for city_id in CITY_CONFIG:
                for cell_code in CELLS:
                    value = row[f"{city_id}_{cell_code}"]
                    if value == "":
                        continue
                    observations.append(
                        (city_id, cell_code, timestamp, float(value))
                    )
    if not observations:
        raise ValueError("В исходном CSV нет наблюдений для импорта.")
    return cities, cells, observations


def import_data(source: Path, sites_path: Path, source_meta_path: Path,
                boundaries_path: Path, database: Path) -> int:
    cities, cells, observations = _read_inputs(
        source, sites_path, source_meta_path, boundaries_path
    )
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript(SCHEMA)
        with connection:
            connection.executemany(
                """
                INSERT INTO cities (id, name, timezone) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name, timezone = excluded.timezone
                """,
                [(city["id"], city["name"], city["timezone"]) for city in cities],
            )
            connection.executemany(
                """
                INSERT INTO cells
                    (city_id, code, name, latitude, longitude, in_city)
                VALUES (:city_id, :code, :name, :latitude, :longitude, :in_city)
                ON CONFLICT(city_id, code) DO UPDATE SET
                    name = excluded.name,
                    latitude = excluded.latitude,
                    longitude = excluded.longitude,
                    in_city = excluded.in_city
                """,
                cells,
            )
            connection.execute(
                """
                INSERT INTO import_runs
                    (source_name, source_sha256, schema_version, imported_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(source_sha256, schema_version) DO UPDATE SET
                    source_name = excluded.source_name,
                    imported_at = excluded.imported_at
                """,
                (source.name, source_hash, datetime.now(timezone.utc).isoformat()),
            )
            run_id = connection.execute(
                "SELECT id FROM import_runs WHERE source_sha256 = ? AND schema_version = 1",
                (source_hash,),
            ).fetchone()[0]
            connection.executemany(
                """
                INSERT INTO observations
                    (city_id, cell_code, utc_timestamp, temperature_c, import_run_id)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(city_id, cell_code, utc_timestamp) DO UPDATE SET
                    temperature_c = excluded.temperature_c,
                    import_run_id = excluded.import_run_id
                """,
                [(*observation, run_id) for observation in observations],
            )
    return len(observations)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Импортировать почасовые профили ERA5-Land в SQLite."
    )
    parser.add_argument("--source", type=Path, required=True, help="Путь к CSV.gz.")
    parser.add_argument("--sites", type=Path, required=True, help="Путь к sites.json.")
    parser.add_argument(
        "--source-metadata",
        type=Path,
        required=True,
        help="Путь к data/sources.json с координатами сетки.",
    )
    parser.add_argument(
        "--boundaries",
        type=Path,
        required=True,
        help="Путь к data/boundaries.json.",
    )
    parser.add_argument("--database", type=Path, required=True, help="Файл SQLite.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    count = import_data(
        args.source, args.sites, args.source_metadata, args.boundaries, args.database
    )
    print(f"Импортировано наблюдений: {count}")
    print(f"База данных: {args.database.resolve()}")


if __name__ == "__main__":
    main()
