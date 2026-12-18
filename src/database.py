
"""SQLite persistence layer for RentWise listings."""
from __future__ import annotations
import json
from datetime import datetime, timezone, timedelta

from pathlib import Path
import sqlite3

import pandas as pd

DEFAULT_DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "rentwise.db"
)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS rental_listings (
    listing_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    locality TEXT NOT NULL,
    monthly_rent REAL NOT NULL,
    area_sqft INTEGER NOT NULL,
    bedrooms INTEGER NOT NULL,
    furnishing TEXT NOT NULL,
    deposit REAL NOT NULL,
    property_type TEXT NOT NULL,
    listing_url TEXT,
    posted_date TEXT,
    city TEXT,
    state TEXT,
    latitude REAL,
    longitude REAL
);  
"""
CREATE_LOCATION_CACHE_SQL = """
CREATE TABLE IF NOT EXISTS location_cache (
    cache_id INTEGER PRIMARY KEY AUTOINCREMENT,
    locality TEXT NOT NULL,
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'India',
    origin_data TEXT NOT NULL,
    nearby_data TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    UNIQUE(locality, city, state, country)
);
"""

LISTING_COLUMNS = [
    "listing_id",
    "source",
    "locality",
    "monthly_rent",
    "area_sqft",
    "bedrooms",
    "furnishing",
    "deposit",
    "property_type",
    "listing_url",
    "posted_date",
    "city",
    "state",
    "latitude",
    "longitude",
]


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> Path:
    """Create the listings table and add missing location columns."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(path) as conn:
        conn.execute(CREATE_TABLE_SQL)

        existing_columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(rental_listings)"
            ).fetchall()
        }

        location_columns = {
            "city": "TEXT",
            "state": "TEXT",
            "latitude": "REAL",
            "longitude": "REAL",
        }

        for column, column_type in location_columns.items():
            if column not in existing_columns:
                conn.execute(
                    f"ALTER TABLE rental_listings "
                    f"ADD COLUMN {column} {column_type}"
                )

        conn.execute(CREATE_TABLE_SQL)
        conn.execute(CREATE_LOCATION_CACHE_SQL)
        conn.commit()

    return path


def upsert_listings(
    df: pd.DataFrame,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    """Insert or replace city-aware listings; return rows written."""

    required = [
        "listing_id",
        "source",
        "locality",
        "monthly_rent",
        "area_sqft",
        "bedrooms",
        "furnishing",
        "deposit",
        "property_type",
        "listing_url",
        "posted_date",
        "city",
        "state",
    ]

    missing = [column for column in required if column not in df.columns]

    if missing:
        raise ValueError(
            f"Cannot save listings. Missing columns: {', '.join(missing)}"
        )

    for column in ("city", "state"):
        invalid = (
            df[column].isna()
            | df[column].astype(str).str.strip().eq("")
        )

        if invalid.any():
            raise ValueError(
                f"Cannot save listings with missing {column}."
            )

    if (
        ("latitude" in df.columns) != ("longitude" in df.columns)
    ):
        raise ValueError(
            "Latitude and longitude must both be provided as columns."
        )

    # Optional coordinates are stored as NULL when not supplied.
    records_df = df.copy()

    for column in ("latitude", "longitude"):
        if column not in records_df.columns:
            records_df[column] = None

    records_df = records_df[LISTING_COLUMNS]

    # Convert NaN/NaT to actual Python None for SQLite NULL values.
    records_df = records_df.astype(object).where(
        pd.notna(records_df), None
    )

    records = records_df.values.tolist()

    path = init_db(db_path)
    placeholders = ", ".join(["?"] * len(LISTING_COLUMNS))

    sql = f"""
        INSERT OR REPLACE INTO rental_listings
        ({", ".join(LISTING_COLUMNS)})
        VALUES ({placeholders})
    """

    with sqlite3.connect(path) as conn:
        conn.executemany(sql, records)
        conn.commit()

    return len(records)


def load_all_listings(
    db_path: str | Path = DEFAULT_DB_PATH,
) -> pd.DataFrame:
    """Read all listings from SQLite into a DataFrame."""
    path = init_db(db_path)

    with sqlite3.connect(path) as conn:
        return pd.read_sql_query(
            "SELECT * FROM rental_listings",
            conn,
        )

def get_location_cache(
    locality: str,
    city: str,
    state: str,
    country: str = "India",
    db_path: str | Path = DEFAULT_DB_PATH,
    max_age_days: int = 30,
) -> dict | None:
    """Retrieve cached location data if it has not expired."""

    path = init_db(db_path)

    with sqlite3.connect(path) as conn:
        row = conn.execute(
            """
            SELECT origin_data, nearby_data, fetched_at
            FROM location_cache
            WHERE LOWER(locality) = LOWER(?)
              AND LOWER(city) = LOWER(?)
              AND LOWER(state) = LOWER(?)
              AND LOWER(country) = LOWER(?)
            """,
            (locality.strip(), city.strip(), state.strip(), country.strip()),
        ).fetchone()

    if row is None:
        return None

    origin_json, nearby_json, fetched_at = row

    try:
        cached_time = datetime.fromisoformat(fetched_at)
        if cached_time.tzinfo is None:
            cached_time = cached_time.replace(tzinfo=timezone.utc)

        age = datetime.now(timezone.utc) - cached_time

        if age > timedelta(days=max_age_days):
            return None

        return {
            "origin": json.loads(origin_json),
            "nearby": json.loads(nearby_json),
            "fetched_at": fetched_at,
        }

    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def save_location_cache(
    locality: str,
    city: str,
    state: str,
    origin: dict,
    nearby: list[dict],
    country: str = "India",
    db_path: str | Path = DEFAULT_DB_PATH,
) -> None:
    """Insert or update cached geographic discovery results."""

    path = init_db(db_path)

    fetched_at = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            INSERT INTO location_cache (
                locality,
                city,
                state,
                country,
                origin_data,
                nearby_data,
                fetched_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(locality, city, state, country)
            DO UPDATE SET
                origin_data = excluded.origin_data,
                nearby_data = excluded.nearby_data,
                fetched_at = excluded.fetched_at
            """,
            (
                locality.strip(),
                city.strip(),
                state.strip(),
                country.strip(),
                json.dumps(origin),
                json.dumps(nearby),
                fetched_at,
            ),
        )
        conn.commit()    
