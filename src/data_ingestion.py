
"""Data ingestion and schema validation for RentWise."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable
import uuid

import pandas as pd


REQUIRED_COLUMNS: tuple[str, ...] = (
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
)

LOCATION_COLUMNS = ("city", "state")


def validate_schema(
    df: pd.DataFrame,
    required: Iterable[str] = REQUIRED_COLUMNS,
    require_location: bool = False,
) -> None:
    """Validate listing fields and, optionally, geographic identity."""
    required_columns = list(required)

    if require_location:
        required_columns.extend(LOCATION_COLUMNS)

    missing = [col for col in required_columns if col not in df.columns]

    if missing:
        raise ValueError(
            f"Missing required columns: {', '.join(missing)}"
        )

    if require_location:
        for column in LOCATION_COLUMNS:
            invalid = (
                df[column].isna()
                | df[column].astype(str).str.strip().eq("")
            )
            if invalid.any():
                raise ValueError(
                    f"Every listing must have a valid {column}."
                )



def load_csv_listings(csv_path: str | Path) -> pd.DataFrame:
    """Load rental listings and attach location metadata when available."""
    path = Path(csv_path)

    if not path.exists():
        raise FileNotFoundError(f"Dataset not found: {path}")

    df = pd.read_csv(path)
    validate_schema(df)

    # The original sample dataset contains Bengaluru listings.
    # This is a migration for that known dataset, not a general default.
    if "city" not in df.columns and "state" not in df.columns:
        df["city"] = "Bengaluru"
        df["state"] = "Karnataka"
    elif "city" not in df.columns or "state" not in df.columns:
        raise ValueError(
            "CSV must contain both city and state columns."
        )

    validate_schema(df, require_location=True)
    return df




def build_landlord_listing(
    *,
    locality: str,
    monthly_rent: float,
    area_sqft: int,
    bedrooms: int,
    furnishing: str,
    deposit: float,
    city: str | None = None,
    state: str | None = None,
    property_type: str = "Apartment",
    listing_url: str = "",
    posted_date: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    """Create a city-aware listing submitted by a landlord."""

    # Backward compatibility for existing Bengaluru-only calls.
    if city is None and state is None:
        city = "Bengaluru"
        state = "Karnataka"
    elif not city or not state:
        raise ValueError("Both city and state are required.")

    if not locality.strip():
        raise ValueError("Locality is required.")

    if (latitude is None) != (longitude is None):
        raise ValueError(
            "Latitude and longitude must both be provided or omitted."
        )

    today = pd.Timestamp.today().strftime("%Y-%m-%d")

    return {
        "listing_id": f"RW-USR-{uuid.uuid4().hex[:8].upper()}",
        "source": "landlord_submitted",
        "locality": locality.strip(),
        "city": city.strip(),
        "state": state.strip(),
        "latitude": latitude,
        "longitude": longitude,
        "monthly_rent": float(monthly_rent),
        "area_sqft": int(area_sqft),
        "bedrooms": int(bedrooms),
        "furnishing": furnishing.strip(),
        "deposit": float(deposit),
        "property_type": property_type.strip(),
        "listing_url": listing_url.strip(),
        "posted_date": posted_date or today,
    }

