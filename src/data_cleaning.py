"""Data cleaning, standardization, and outlier flagging for RentWise."""
from __future__ import annotations

import numpy as np
import pandas as pd

FURNISHING_MAP = {
    "fully furnished": "Fully Furnished",
    "furnished": "Fully Furnished",
    "full": "Fully Furnished",
    "semi-furnished": "Semi-Furnished",
    "semi furnished": "Semi-Furnished",
    "semifurnished": "Semi-Furnished",
    "unfurnished": "Unfurnished",
    "none": "Unfurnished",
}


def standardize_furnishing(value: object) -> str:
    if pd.isna(value):
        return "Unfurnished"
    key = str(value).strip().lower()
    return FURNISHING_MAP.get(key, "Unfurnished")


def clean_listings(df: pd.DataFrame) -> pd.DataFrame:
    """Clean raw rental listings: types, duplicates, missing values, and outliers."""
    cleaned = df.copy()

    # Trim and normalize text fields
    cleaned["locality"] = (
        cleaned["locality"].fillna("Unknown").astype(str).str.strip().str.title()
    )
    # Preserve common Bengaluru abbreviations
    cleaned["locality"] = cleaned["locality"].replace(
        {"Hsr Layout": "HSR Layout", "Kr Puram": "KR Puram", "Btm Layout": "BTM Layout"}
    )
    cleaned["source"] = cleaned["source"].fillna("unknown").astype(str).str.strip()
    cleaned["property_type"] = (
        cleaned["property_type"].fillna("Apartment").astype(str).str.strip()
    )
    cleaned["furnishing"] = cleaned["furnishing"].apply(standardize_furnishing)

    # Numeric coercion
    for col in ("monthly_rent", "area_sqft", "bedrooms", "deposit"):
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    # Drop rows missing critical identifiers/rent/bedrooms
    cleaned = cleaned.dropna(subset=["listing_id", "monthly_rent", "bedrooms"])
    cleaned = cleaned[(cleaned["monthly_rent"] > 0) & (cleaned["bedrooms"] > 0)]

    # Remove exact duplicate listing_ids (keep first)
    cleaned = cleaned.drop_duplicates(subset=["listing_id"], keep="first").reset_index(
        drop=True
    )

    # Impute missing area_sqft using median for same BHK (fallback overall median)
    bhk_area_medians = cleaned.groupby("bedrooms")["area_sqft"].transform("median")
    cleaned["area_sqft"] = (
        cleaned["area_sqft"].fillna(bhk_area_medians).fillna(cleaned["area_sqft"].median())
    )
    cleaned["area_sqft"] = cleaned["area_sqft"].round().astype(int)

    # Impute missing deposit using 5x monthly_rent median ratio
    median_dep_ratio = (cleaned["deposit"] / cleaned["monthly_rent"]).median()
    if pd.isna(median_dep_ratio) or median_dep_ratio <= 0:
        median_dep_ratio = 5.0
    cleaned["deposit"] = cleaned["deposit"].fillna(
        (cleaned["monthly_rent"] * median_dep_ratio).round(-3)
    )

    cleaned["bedrooms"] = cleaned["bedrooms"].astype(int)
    cleaned["posted_date"] = pd.to_datetime(cleaned["posted_date"], errors="coerce").dt.strftime(
        "%Y-%m-%d"
    )

    # Flag rent outliers per (locality, bedrooms) using IQR rule
    cleaned["is_rent_outlier"] = False
    for (_, _), grp in cleaned.groupby(["locality", "bedrooms"]):
        if len(grp) < 4:
            continue
        q1 = grp["monthly_rent"].quantile(0.25)
        q3 = grp["monthly_rent"].quantile(0.75)
        iqr = q3 - q1
        upper = q3 + 2.0 * iqr if iqr > 0 else q3 * 1.8
        lower = max(0, q1 - 2.0 * iqr)
        outlier_idx = grp[(grp["monthly_rent"] > upper) | (grp["monthly_rent"] < lower)].index
        cleaned.loc[outlier_idx, "is_rent_outlier"] = True

    return cleaned
