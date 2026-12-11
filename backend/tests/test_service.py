from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from app.service import _matches_range, get_night_profile, list_nights


def test_ranges_are_non_overlapping_and_respect_inclusive_edges() -> None:
    assert _matches_range(-2.0, "cold")
    assert _matches_range(0.0, "cold")
    assert not _matches_range(0.0, "target")
    assert _matches_range(0.1, "target")
    assert _matches_range(2.0, "target")
    assert not _matches_range(2.0, "warm")
    assert _matches_range(2.1, "warm")
    assert _matches_range(6.0, "warm")
    assert not _matches_range(-2.1, "cold")
    assert not _matches_range(6.1, "warm")


def make_database(
    temperatures: list[float | None], nights: int = 1
) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE cities (id TEXT PRIMARY KEY, name TEXT, timezone TEXT);
        CREATE TABLE cells (
            city_id TEXT, code TEXT, name TEXT, latitude REAL, longitude REAL,
            in_city INTEGER, PRIMARY KEY (city_id, code)
        );
        CREATE TABLE observations (
            city_id TEXT, cell_code TEXT, utc_timestamp TEXT,
            temperature_c REAL, PRIMARY KEY (city_id, cell_code, utc_timestamp)
        );
        INSERT INTO cities VALUES ('Omsk', 'Омск', 'Asia/Omsk');
        """
    )
    cells = ("C", "N", "NE", "E", "SE", "S", "SW", "W", "NW")
    connection.executemany(
        "INSERT INTO cells VALUES ('Omsk', ?, ?, 55, 73, 1)",
        [(cell, cell) for cell in cells],
    )
    for day_offset in range(nights):
        for hour, temperature in enumerate(temperatures):
            timestamp = datetime(1998, 4, 1, 14, tzinfo=timezone.utc) + timedelta(
                days=day_offset, hours=hour
            )
            stamp = timestamp.strftime("%Y-%m-%dT%H:%M:%SZ")
            for cell in cells:
                value = temperature if cell == "C" else 3.0
                connection.execute(
                    "INSERT INTO observations VALUES ('Omsk', ?, ?, ?)",
                    (cell, stamp, value),
                )
    return connection


def test_event_uses_three_interior_hours_across_midnight() -> None:
    temperatures = [1.0] * 12
    temperatures[2:5] = [-1.0, -0.5, -0.1]
    connection = make_database(temperatures)

    result = get_night_profile(connection, "Omsk", date(1998, 4, 1))

    assert result["event"] is True
    filtered = list_nights(connection, "Omsk", 4, "target", 1)
    assert filtered["total"] == 1
    assert filtered["items"][0]["q"] == 1.0
    assert list_nights(connection, "Omsk", 4, "cold", 1)["total"] == 0
    assert result["series"][0]["points"][0]["time"] == "21:00"
    assert result["series"][0]["points"][-1]["time"] == "08:00"
    connection.close()


def test_boundary_hours_do_not_count_toward_cold_event() -> None:
    temperatures = [-1.0] + [1.0] * 10 + [-1.0]
    connection = make_database(temperatures)

    result = get_night_profile(connection, "Omsk", date(1998, 4, 1))

    assert result["q"] == -1.0
    assert result["event"] is False
    connection.close()


def test_event_requires_three_strictly_negative_interior_hours() -> None:
    temperatures = [1.0] * 12
    temperatures[1:3] = [-1.0, -1.0]
    connection = make_database(temperatures)
    assert get_night_profile(connection, "Omsk", date(1998, 4, 1))["event"] is False
    connection.close()

    temperatures = [1.0] * 12
    temperatures[1:4] = [-1.0, 0.0, -1.0]
    connection = make_database(temperatures)
    assert get_night_profile(connection, "Omsk", date(1998, 4, 1))["event"] is False
    connection.close()


def test_missing_interior_value_is_not_reported_as_no_event() -> None:
    temperatures = [1.0] * 12
    temperatures[4] = None
    connection = make_database(temperatures)

    result = get_night_profile(connection, "Omsk", date(1998, 4, 1))

    assert result["complete"] is False
    assert result["event"] is None
    connection.close()


def test_missing_neighbor_keeps_known_center_event_and_marks_profile_incomplete() -> None:
    connection = make_database([1.0] * 12)
    connection.execute(
        "DELETE FROM observations WHERE city_id = 'Omsk' AND cell_code = 'N'"
    )

    result = get_night_profile(connection, "Omsk", date(1998, 4, 1))

    assert result["complete"] is False
    assert result["event"] is False
    assert result["series"][1]["cell"] == "N"
    assert all(point["temperature"] is None for point in result["series"][1]["points"])
    connection.close()


def test_missing_boundary_value_is_counted_as_unclassifiable() -> None:
    connection = make_database([1.0] * 12)
    baseline = list_nights(connection, "Omsk", 4, "target", 1)
    connection.execute(
        "DELETE FROM observations WHERE city_id = 'Omsk' AND cell_code = 'C' "
        "AND utc_timestamp = '1998-04-01T14:00:00Z'"
    )

    result = list_nights(connection, "Omsk", 4, "target", 1)

    assert result["total"] == 0
    assert result["summary"]["unclassifiable"] == baseline["summary"]["unclassifiable"] + 1
    connection.close()


def test_pagination_limits_results_to_five() -> None:
    connection = make_database([1.0] * 12, nights=8)
    result = list_nights(connection, "Omsk", 4, "target", 1)

    assert result["page_size"] == 5
    assert len(result["items"]) == 5
    assert result["total"] == 8
    assert result["pages"] == 2
    connection.close()


def test_rejects_dates_outside_demo_period() -> None:
    connection = make_database([1.0] * 12)
    with pytest.raises(ValueError):
        get_night_profile(connection, "Omsk", date(1998, 6, 1))
    connection.close()
