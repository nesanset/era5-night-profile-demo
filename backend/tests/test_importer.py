from __future__ import annotations

import csv
import gzip
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from tools.import_era5 import CELLS, import_data


def create_inputs(directory: Path) -> tuple[Path, Path, Path, Path]:
    sites_path = directory / "sites.json"
    source_meta_path = directory / "sources.json"
    boundaries_path = directory / "boundaries.json"
    source_path = directory / "spring_1998.csv.gz"
    cities = [
        {"id": city_id, "name": city_name}
        for city_id, city_name in (("Omsk", "Омск"), ("Kurgan", "Курган"))
    ]
    sites_path.write_text(json.dumps(cities), encoding="utf-8")
    coordinates = [
        {
            "site": city_id,
            "cell": cell,
            "latitude": 0.0,
            "longitude": 0.0,
        }
        for city_id in ("Omsk", "Kurgan")
        for cell in CELLS
    ]
    source_meta_path.write_text(
        json.dumps({"1998": {"coordinates": coordinates}}), encoding="utf-8"
    )
    polygon = {
        "type": "Polygon",
        "coordinates": [[[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]],
    }
    boundaries_path.write_text(
        json.dumps(
            {
                f"{city_id}_city": {"geojson": polygon}
                for city_id in ("Omsk", "Kurgan")
            }
        ),
        encoding="utf-8",
    )
    columns = ["utc"] + [
        f"{city_id}_{cell}"
        for city_id in ("Omsk", "Kurgan")
        for cell in CELLS
    ]
    with gzip.open(source_path, "wt", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(columns)
        writer.writerow(["1998-04-01T00:00"] + ["1.5"] * (len(columns) - 1))
        writer.writerow(["1998-04-01T01:00"] + ["2.0"] * (len(columns) - 1))
    return source_path, sites_path, source_meta_path, boundaries_path


def test_import_is_repeatable_and_keeps_source_hash(tmp_path: Path) -> None:
    source, sites, source_meta, boundaries = create_inputs(tmp_path)
    database = tmp_path / "demo.sqlite3"
    inputs = (source, sites, source_meta, boundaries, database)

    assert import_data(*inputs) == 36
    assert import_data(*inputs) == 36

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM observations").fetchone()[0] == 36
        assert connection.execute("SELECT COUNT(*) FROM import_runs").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM cells").fetchone()[0] == 18
