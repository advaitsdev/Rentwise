"""End-to-end RentWise data pipeline runner."""
from __future__ import annotations

from pathlib import Path
import pandas as pd

from src.data_ingestion import load_csv_listings
from src.data_cleaning import clean_listings
from src.feature_engineering import engineer_features
from src.scoring_engine import score_properties
from src.database import upsert_listings, load_all_listings, DEFAULT_DB_PATH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RAW_CSV = PROJECT_ROOT / "data" / "raw" / "bengaluru_rentals_sample.csv"
DEFAULT_PROCESSED_CSV = PROJECT_ROOT / "data" / "processed" / "bengaluru_rentals_scored.csv"


def run_pipeline(
    raw_csv: str | Path = DEFAULT_RAW_CSV,
    processed_csv: str | Path = DEFAULT_PROCESSED_CSV,
    db_path: str | Path = DEFAULT_DB_PATH,
    sync_db: bool = True,
) -> pd.DataFrame:
    """Run ingest -> clean -> persist -> engineer -> score."""
    raw_df = load_csv_listings(raw_csv)
    cleaned_df = clean_listings(raw_df)

    if sync_db:
        upsert_listings(cleaned_df, db_path=db_path)
        working_df = clean_listings(load_all_listings(db_path=db_path))
    else:
        working_df = cleaned_df

    featured_df = engineer_features(working_df)
    scored_df = score_properties(featured_df)

    out_path = Path(processed_csv)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    scored_df.to_csv(out_path, index=False)
    return scored_df


if __name__ == "__main__":
    result = run_pipeline()
    print(f"Pipeline complete: {len(result)} scored listings saved to {DEFAULT_PROCESSED_CSV}")
    print(result[["listing_id", "locality", "bedrooms", "monthly_rent", "area_sqft", "value_score", "value_tier"]].head(5).to_string(index=False))
