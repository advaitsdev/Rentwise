
"""Tests for locality-level rental market comparison."""

import pandas as pd

from src.locality_comparison import compare_localities


def test_locality_comparison():

    df = pd.DataFrame([
        {
            "listing_id": "A1",
            "locality": "Whitefield",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 25000,
            "rent_per_sqft": 25,
            "deposit": 100000,
            "value_score": 8.2,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "A2",
            "locality": "Whitefield",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 27000,
            "rent_per_sqft": 27,
            "deposit": 108000,
            "value_score": 7.8,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "A3",
            "locality": "Whitefield",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 29000,
            "rent_per_sqft": 29,
            "deposit": 116000,
            "value_score": 7.5,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "B1",
            "locality": "Sarjapur",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 20000,
            "rent_per_sqft": 20,
            "deposit": 80000,
            "value_score": 8.5,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "B2",
            "locality": "Sarjapur",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 22000,
            "rent_per_sqft": 22,
            "deposit": 88000,
            "value_score": 8.0,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "B3",
            "locality": "Sarjapur",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 24000,
            "rent_per_sqft": 24,
            "deposit": 96000,
            "value_score": 7.8,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "C1",
            "locality": "Electronic City",
            "city": "Bengaluru",
            "state": "Karnataka",
            "bedrooms": 2,
            "monthly_rent": 18000,
            "rent_per_sqft": 18,
            "deposit": 72000,
            "value_score": 8.0,
            "is_rent_outlier": False,
        },
        {
            "listing_id": "D1",
            "locality": "Whitefield",
            "city": "Hyderabad",
            "state": "Telangana",
            "bedrooms": 2,
            "monthly_rent": 15000,
            "rent_per_sqft": 15,
            "deposit": 60000,
            "value_score": 9.0,
            "is_rent_outlier": False,
        },
    ])

    result = compare_localities(
        df,
        city="Bengaluru",
        state="Karnataka",
        bedrooms=2,
        min_listings=3,
    )

    # Only Bengaluru listings should be included.
    assert "Whitefield" in result["locality"].values

    whitefield = result[
        result["locality"] == "Whitefield"
    ].iloc[0]

    # Whitefield median: (25000 + 27000 + 29000) / 3.
    assert whitefield["median_rent"] == 27000

    # Whitefield has three listings.
    assert whitefield["listing_count"] == 3

    # Electronic City has only one listing.
    electronic_city = result[
        result["locality"] == "Electronic City"
    ].iloc[0]

    assert electronic_city["sufficient_data"] == False

    # Hyderabad must not enter Bengaluru comparisons.
    assert not (
        (result["locality"] == "Whitefield")
        & (result["listing_count"] == 4)
    ).any()

    print("Locality comparison test passed!")


if __name__ == "__main__":
    test_locality_comparison()
