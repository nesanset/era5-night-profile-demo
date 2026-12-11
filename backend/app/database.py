from __future__ import annotations

import os
import sqlite3
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = BACKEND_ROOT / "data" / "demo.sqlite3"


def database_path() -> Path:
    return Path(os.environ.get("NIGHT_PROFILE_DB", DEFAULT_DATABASE))


def connect(database: str | Path | None = None) -> sqlite3.Connection:
    path = Path(database) if database is not None else database_path()
    if not path.is_file():
        raise FileNotFoundError(
            f"База данных не найдена: {path}. Запустите импортёр данных."
        )
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection
