
"""Locality-level rental market comparison for RentWise."""

from __future__ import annotations

import pandas as pd


def compare_localities(
    df: pd.DataFrame,
    city: str,
    state: str,
    bedrooms: int,
    min_listings: int = 3,
    exclude_outliers: bool = True,
) -> pd.DataFrame:
    """
    Compare rental market metrics across localities.

    Comparisons are restricted to the requested city, state and BHK.
    Localities with fewer than min_listings are retained but flagged
    as having insufficient data.
    """

    required_columns = {
        "locality",
        "city",
        "state",
        "bedrooms",
        "monthly_rent",
        "rent_per_sqft",
        "deposit",
        "value_score",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    if min_listings < 1:
        raise ValueError("min_listings must be at least 1.")

    if bedrooms < 1:
        raise ValueError("Bedrooms must be at least 1.")

    data = df.copy()

    # Restrict comparisons to the selected geographic area.
    city_mask = (
        data["city"].fillna("").astype(str).str.strip().str.casefold()
        == city.strip().casefold()
    )

    state_mask = (
        data["state"].fillna("").astype(str).str.strip().str.casefold()
        == state.strip().casefold()
    )

    bedroom_mask = data["bedrooms"] == bedrooms

    data = data[city_mask & state_mask & bedroom_mask].copy()

    if data.empty:
        return pd.DataFrame()

    # Exclude flagged outliers from market statistics.
    if exclude_outliers and "is_rent_outlier" in data.columns:
        data = data[~data["is_rent_outlier"].fillna(False)]

    if data.empty:
        return pd.DataFrame()

    # Remove records without a locality.
    data = data[
        data["locality"].notna()
        & data["locality"].astype(str).str.strip().ne("")
    ].copy()

    if data.empty:
        return pd.DataFrame()

    # Aggregate rental metrics by locality.
    comparison = (
        data.groupby("locality", as_index=False)
        .agg(
            listing_count=("listing_id", "count")
            if "listing_id" in data.columns
            else ("monthly_rent", "count"),

            median_rent=("monthly_rent", "median"),
            average_rent=("monthly_rent", "mean"),
            median_rent_per_sqft=("rent_per_sqft", "median"),
            median_deposit=("deposit", "median"),
            median_value_score=("value_score", "median"),
        )
    )

    comparison["median_rent"] = comparison["median_rent"].round(0)
    comparison["average_rent"] = comparison["average_rent"].round(0)
    comparison["median_rent_per_sqft"] = (
        comparison["median_rent_per_sqft"].round(2)
    )
    comparison["median_deposit"] = (
        comparison["median_deposit"].round(0)
    )
    comparison["median_value_score"] = (
        comparison["median_value_score"].round(2)
    )

    comparison["sufficient_data"] = (
        comparison["listing_count"] >= min_listings
    )

    comparison = comparison.sort_values(
        ["sufficient_data", "median_rent"],
        ascending=[False, True],
    ).reset_index(drop=True)

    return comparison
