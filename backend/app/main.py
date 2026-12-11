from __future__ import annotations

import logging
from contextlib import closing
from datetime import date
from sqlite3 import Error as SQLiteError

from fastapi import FastAPI, HTTPException, Query

from .database import connect
from .service import get_night_profile, list_cities, list_nights


app = FastAPI(
    title="Ночные температурные профили ERA5-Land",
    description="Локальный учебный прототип для исследования температурных ночей.",
    version="1.0.0",
)
logger = logging.getLogger(__name__)


def _with_database(action):
    try:
        with closing(connect()) as connection:
            return action(connection)
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except SQLiteError as error:
        logger.exception("Ошибка чтения локальной SQLite-базы")
        raise HTTPException(
            status_code=500, detail="Не удалось прочитать локальную базу данных."
        ) from error


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/cities")
def cities() -> list[dict]:
    return _with_database(list_cities)


@app.get("/api/nights")
def nights(
    city: str = Query(min_length=1),
    month: int = Query(ge=4, le=5),
    range_id: str = Query(alias="range", pattern="^(cold|target|warm)$"),
    page: int = Query(default=1, ge=1),
) -> dict:
    try:
        return _with_database(
            lambda connection: list_nights(
                connection, city, month, range_id, page
            )
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Город не найден.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/nights/{night_date}/profile")
def night_profile(
    night_date: date,
    city: str = Query(min_length=1),
) -> dict:
    try:
        return _with_database(
            lambda connection: get_night_profile(connection, city, night_date)
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Город не найден.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
