
"""Feature engineering for multi-city rental value analysis."""
from __future__ import annotations

import numpy as np
import pandas as pd

FURNISHING_SCORE_MAP = {
    "Fully Furnished": 1.0,
    "Semi-Furnished": 0.65,
    "Unfurnished": 0.30,
}


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute per-listing and city-aware peer-group comparison features."""

    feat = df.copy()

    feat["rent_per_sqft"] = (
        feat["monthly_rent"] / feat["area_sqft"]
    ).round(2)

    feat["deposit_months"] = (
        feat["deposit"] / feat["monthly_rent"]
    ).round(2)

    feat["furnishing_numeric"] = (
        feat["furnishing"]
        .map(FURNISHING_SCORE_MAP)
        .fillna(0.30)
    )

    # Use city-aware peer groups when city is available.
    if "city" in feat.columns:
        feat["city"] = feat["city"].fillna("Unknown").astype(str).str.strip()
        if "state" in feat.columns:
            feat["state"] = (
                feat["state"].fillna("Unknown").astype(str).str.strip()
            )

            peer_group_cols = [
                "state", "city", "locality", "bedrooms"
            ]

            fallback_group_cols = ["state", "city", "bedrooms"]

        else:
            peer_group_cols = ["city", "locality", "bedrooms"]
            fallback_group_cols = ["city", "bedrooms"]
    else:
        # Backward compatibility with the existing Bengaluru dataset.
        peer_group_cols = ["locality", "bedrooms"]
        fallback_group_cols = ["bedrooms"]

    # Exclude flagged outliers when possible.
    non_outliers = (
        feat[~feat["is_rent_outlier"]]
        if "is_rent_outlier" in feat.columns
        else feat
    )

    peer_stats = (
        non_outliers
        .groupby(peer_group_cols, as_index=False)
        .agg(
            peer_median_rent=("monthly_rent", "median"),
            peer_median_rent_sqft=("rent_per_sqft", "median"),
            peer_median_area=("area_sqft", "median"),
        )
    )

    feat = feat.merge(
        peer_stats,
        on=peer_group_cols,
        how="left",
    )

    # City-aware fallback medians.
    feat["peer_median_rent"] = feat["peer_median_rent"].fillna(
        feat.groupby(fallback_group_cols)["monthly_rent"].transform("median")
    )

    feat["peer_median_rent_sqft"] = feat[
        "peer_median_rent_sqft"
    ].fillna(
        feat.groupby(fallback_group_cols)["rent_per_sqft"].transform("median")
    )

    feat["peer_median_area"] = feat["peer_median_area"].fillna(
        feat.groupby(fallback_group_cols)["area_sqft"].transform("median")
    )

    feat["rent_vs_peer_pct"] = (
        (
            (feat["monthly_rent"] - feat["peer_median_rent"])
            / feat["peer_median_rent"]
        ) * 100
    ).round(1)

    return feat
