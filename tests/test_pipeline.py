"""Unit tests for the RentWise data engineering and scoring pipeline."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import pandas as pd

from src.data_ingestion import load_csv_listings, build_landlord_listing, validate_schema
from src.data_cleaning import clean_listings
from src.feature_engineering import engineer_features
from src.scoring_engine import score_properties
from src.database import upsert_listings, load_all_listings
from src.pipeline import run_pipeline, DEFAULT_RAW_CSV


class TestRentWisePipeline(unittest.TestCase):
    def test_sample_csv_loads_and_validates(self) -> None:
        df = load_csv_listings(DEFAULT_RAW_CSV)
        self.assertGreater(len(df), 100)
        validate_schema(df)

    def test_cleaning_removes_duplicates_and_standardizes(self) -> None:
        raw = load_csv_listings(DEFAULT_RAW_CSV)
        cleaned = clean_listings(raw)
        self.assertEqual(cleaned["listing_id"].nunique(), len(cleaned))
        self.assertLess(len(cleaned), len(raw))  # duplicates dropped
        self.assertTrue(
            set(cleaned["furnishing"].unique()).issubset(
                {"Fully Furnished", "Semi-Furnished", "Unfurnished"}
            )
        )
        self.assertEqual(cleaned["area_sqft"].isna().sum(), 0)
        self.assertEqual(cleaned["deposit"].isna().sum(), 0)
        self.assertTrue(cleaned["is_rent_outlier"].any())

    def test_scoring_bounds_and_ordering(self) -> None:
        raw = load_csv_listings(DEFAULT_RAW_CSV)
        scored = score_properties(engineer_features(clean_listings(raw)))
        self.assertTrue((scored["value_score"] >= 0.0).all())
        self.assertTrue((scored["value_score"] <= 10.0).all())
        self.assertTrue(scored["value_score"].is_monotonic_decreasing)

    def test_sqlite_roundtrip_and_landlord_submission(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "test.db"
            out_csv = Path(tmp) / "scored.csv"
            scored = run_pipeline(DEFAULT_RAW_CSV, out_csv, db_file, sync_db=True)
            self.assertTrue(out_csv.exists())
            self.assertGreater(len(scored), 100)

            new_listing = build_landlord_listing(
                locality="Whitefield",
                monthly_rent=21000,
                area_sqft=1150,
                bedrooms=2,
                furnishing="Semi-Furnished",
                deposit=80000,
            )
            upsert_listings(pd.DataFrame([new_listing]), db_file)
            all_rows = load_all_listings(db_file)
            self.assertIn(new_listing["listing_id"], set(all_rows["listing_id"]))


if __name__ == "__main__":
    unittest.main()
