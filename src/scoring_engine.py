
"""Transparent, city-aware peer-group normalized rental scoring engine."""
from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_WEIGHTS: dict[str, float] = {
    "rental_affordability": 0.35,
    "rent_per_sqft": 0.30,
    "space": 0.15,
    "deposit_affordability": 0.10,
    "furnishing": 0.10,
}


def _min_max_score(
    series: pd.Series,
    *,
    lower_is_better: bool,
) -> pd.Series:
    """Normalize a series to [0, 1] within a peer group."""

    s_min = series.min()
    s_max = series.max()

    if pd.isna(s_min) or pd.isna(s_max) or np.isclose(s_min, s_max):
        return pd.Series(0.75, index=series.index, dtype=float)

    norm = (series - s_min) / (s_max - s_min)

    return (1.0 - norm) if lower_is_better else norm


def score_properties(
    df: pd.DataFrame,
    weights: dict[str, float] | None = None,
) -> pd.DataFrame:
    """Calculate value scores within city-locality-bedroom peer groups."""

    w = weights or DEFAULT_WEIGHTS

    if set(w) != set(DEFAULT_WEIGHTS):
        raise ValueError("Weights must contain exactly the five scoring features.")

    if not np.isclose(sum(w.values()), 1.0):
        raise ValueError(
            f"Scoring weights must sum to 1.0, got {sum(w.values()):.3f}"
        )

    scored = df.copy()

    # Preserve compatibility with the existing single-city dataset.
    if "city" in scored.columns:
        scored["city"] = (
            scored["city"].fillna("Unknown").astype(str).str.strip()
        )
        if "state" in scored.columns:
            scored["state"] = (
                scored["state"].fillna("Unknown").astype(str).str.strip()
            )

            peer_group_cols = [
                "state", "city", "locality", "bedrooms"
            ]
        else:
            peer_group_cols = ["city", "locality", "bedrooms"]
    else:
        peer_group_cols = ["locality", "bedrooms"]

    sub_cols = [
        "score_rent",
        "score_rent_sqft",
        "score_space",
        "score_deposit",
        "score_furnishing",
    ]

    for col in sub_cols:
        scored[col] = 0.0

    for _, grp in scored.groupby(peer_group_cols):
        idx = grp.index

        scored.loc[idx, "score_rent"] = _min_max_score(
            grp["monthly_rent"],
            lower_is_better=True,
        )

        scored.loc[idx, "score_rent_sqft"] = _min_max_score(
            grp["rent_per_sqft"],
            lower_is_better=True,
        )

        scored.loc[idx, "score_space"] = _min_max_score(
            grp["area_sqft"],
            lower_is_better=False,
        )

        scored.loc[idx, "score_deposit"] = _min_max_score(
            grp["deposit_months"],
            lower_is_better=True,
        )

        scored.loc[idx, "score_furnishing"] = (
            grp["furnishing_numeric"].astype(float)
        )

    raw_score = (
        scored["score_rent"] * w["rental_affordability"]
        + scored["score_rent_sqft"] * w["rent_per_sqft"]
        + scored["score_space"] * w["space"]
        + scored["score_deposit"] * w["deposit_affordability"]
        + scored["score_furnishing"] * w["furnishing"]
    )

    scored["value_score"] = (
        raw_score * 10.0
    ).clip(0.0, 10.0).round(2)

    scored["value_tier"] = pd.cut(
        scored["value_score"],
        bins=[-0.1, 5.0, 7.0, 8.5, 10.1],
        labels=["Overpriced", "Fair", "Good Value", "Top Deal"],
    ).astype(str)

    return scored.sort_values(
        "value_score",
        ascending=False,
    ).reset_index(drop=True)
