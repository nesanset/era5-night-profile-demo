from __future__ import annotations

import sqlite3
from calendar import monthrange
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


CELLS = ("C", "N", "NE", "E", "SE", "S", "SW", "W", "NW")
CELL_NAMES = {
    "C": "Центр",
    "N": "Север",
    "NE": "Северо-восток",
    "E": "Восток",
    "SE": "Юго-восток",
    "S": "Юг",
    "SW": "Юго-запад",
    "W": "Запад",
    "NW": "Северо-запад",
}
RANGES = {
    "cold": ("[-2, 0] °C", -2.0, 0.0, True),
    "target": ("(0, 2] °C", 0.0, 2.0, False),
    "warm": ("(2, 6] °C", 2.0, 6.0, False),
}
UTC = timezone.utc


def _night_slots(day: date, zone: ZoneInfo) -> list[datetime]:
    local_start = datetime.combine(day, time(21), tzinfo=zone)
    start_utc = local_start.astimezone(UTC)
    return [
        (start_utc + timedelta(hours=index)).astimezone(zone)
        for index in range(12)
    ]


def _matches_range(q: float, range_id: str) -> bool:
    _, lower, upper, include_lower = RANGES[range_id]
    return (lower <= q if include_lower else lower < q) and q <= upper


def _all_city_observations(
    connection: sqlite3.Connection, city_id: str
) -> tuple[sqlite3.Row, list[sqlite3.Row]]:
    city = connection.execute(
        "SELECT id, name, timezone FROM cities WHERE id = ?", (city_id,)
    ).fetchone()
    if city is None:
        raise KeyError(city_id)
    rows = connection.execute(
        """
        SELECT observations.cell_code, observations.utc_timestamp,
               observations.temperature_c
        FROM observations
        JOIN cells
          ON cells.city_id = observations.city_id
         AND cells.code = observations.cell_code
        WHERE observations.city_id = ?
        ORDER BY observations.utc_timestamp
        """,
        (city_id,),
    ).fetchall()
    return city, rows


def _build_nights(
    connection: sqlite3.Connection, city_id: str, month: int
) -> list[dict]:
    city, rows = _all_city_observations(connection, city_id)
    zone = ZoneInfo(city["timezone"])
    values: dict[str, dict[str, float]] = {}
    in_city = {
        row["code"]: bool(row["in_city"])
        for row in connection.execute(
            "SELECT code, in_city FROM cells WHERE city_id = ?", (city_id,)
        ).fetchall()
    }
    for row in rows:
        values.setdefault(row["utc_timestamp"], {})[row["cell_code"]] = row[
            "temperature_c"
        ]

    nights = []
    for day_number in range(1, monthrange(1998, month)[1] + 1):
        night_date = date(1998, month, day_number)
        slots = _night_slots(night_date, zone)
        utc_keys = [
            slot.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") for slot in slots
        ]
        profile = {
            cell: [values.get(utc_key, {}).get(cell) for utc_key in utc_keys]
            for cell in CELLS
        }
        center = profile["C"]
        t21, t08 = center[0], center[-1]
        q = min(t21, t08) if t21 is not None and t08 is not None else None
        center_complete = all(value is not None for value in center)
        complete = all(
            value is not None for cell_values in profile.values() for value in cell_values
        )
        event = (
            any(
                all(value is not None and value < 0 for value in center[start : start + 3])
                for start in range(1, 9)
            )
            if center_complete
            else None
        )
        nights.append(
            {
                "date": night_date.isoformat(),
                "q": q,
                "t21": t21,
                "t08": t08,
                "complete": complete,
                "event": event,
                "profile": profile,
                "slots": slots,
                "in_city": in_city,
            }
        )
    return nights


def list_nights(
    connection: sqlite3.Connection,
    city_id: str,
    month: int,
    range_id: str,
    page: int,
    page_size: int = 5,
) -> dict:
    if range_id not in RANGES:
        raise ValueError(f"Неизвестный диапазон: {range_id}")
    all_nights = _build_nights(connection, city_id, month)
    matched = [
        night
        for night in all_nights
        if night["q"] is not None and _matches_range(night["q"], range_id)
    ]
    outside_ranges = sum(
        night["q"] is not None
        and not any(_matches_range(night["q"], candidate) for candidate in RANGES)
        for night in all_nights
    )
    unclassifiable = sum(night["q"] is None for night in all_nights)
    complete_count = sum(night["complete"] for night in matched)
    event_count = sum(night["event"] is True for night in matched)
    no_event_count = sum(night["event"] is False for night in matched)
    start = (page - 1) * page_size
    items = [
        {
            key: night[key]
            for key in ("date", "q", "t21", "t08", "complete", "event")
        }
        for night in matched[start : start + page_size]
    ]
    return {
        "city": city_id,
        "month": month,
        "range": range_id,
        "page": page,
        "page_size": page_size,
        "total": len(matched),
        "pages": (len(matched) + page_size - 1) // page_size,
        "summary": {
            "complete": complete_count,
            "incomplete": len(matched) - complete_count,
            "with_event": event_count,
            "without_event": no_event_count,
            "outside_ranges": outside_ranges,
            "unclassifiable": unclassifiable,
        },
        "items": items,
    }


def get_night_profile(
    connection: sqlite3.Connection, city_id: str, night_date: date
) -> dict:
    if night_date.year != 1998 or night_date.month not in (4, 5):
        raise ValueError("Для прототипа доступны только апрель и май 1998 года.")
    city, _ = _all_city_observations(connection, city_id)
    night = next(
        item
        for item in _build_nights(connection, city_id, night_date.month)
        if item["date"] == night_date.isoformat()
    )
    return {
        "city": city_id,
        "city_name": city["name"],
        "date": night["date"],
        "q": night["q"],
        "t21": night["t21"],
        "t08": night["t08"],
        "complete": night["complete"],
        "event": night["event"],
        "series": [
            {
                "cell": cell,
                "name": CELL_NAMES[cell],
                "location": "в городе" if night["in_city"][cell] else "за городской чертой",
                "category": "center"
                if cell == "C"
                else "inside"
                if night["in_city"][cell]
                else "outside",
                "points": [
                    {
                        "time": slot.strftime("%H:%M"),
                        "temperature": night["profile"][cell][index],
                    }
                    for index, slot in enumerate(night["slots"])
                ],
            }
            for cell in CELLS
        ],
    }


def list_cities(connection: sqlite3.Connection) -> list[dict]:
    return [
        dict(row)
        for row in connection.execute(
            "SELECT id, name, timezone FROM cities ORDER BY name"
        ).fetchall()
    ]
