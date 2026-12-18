
"""Scraper orchestration pipeline for RentWise."""

import asyncio
from pathlib import Path

import pandas as pd

from src.scrapers.demo_scraper import scrape_demo_listings
from src.data_ingestion import validate_schema
from src.data_cleaning import clean_listings
from src.database import upsert_listings, DEFAULT_DB_PATH


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_HTML_PATH = PROJECT_ROOT / "tests" / "fixtures" / "rental_listings.html"


def refresh_listings(
    html_path: str | Path = DEMO_HTML_PATH,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict:
    """
    Scrape demo listings, validate, clean and persist them.
    Returns a summary of the refresh operation.
    """

    # 1. Run asynchronous Playwright scraper
    raw_df = asyncio.run(scrape_demo_listings(html_path))

    if raw_df.empty:
        return {
            "status": "success",
            "scraped": 0,
            "written": 0,
            "message": "No new listings found.",
        }

    # 2. Validate schema
    validate_schema(raw_df)

    # 3. Clean extracted data
    cleaned_df = clean_listings(raw_df)

    # 4. Persist into SQLite
    written = upsert_listings(cleaned_df, db_path=db_path)

    return {
        "status": "success",
        "scraped": len(raw_df),
        "written": written,
        "message": f"Successfully processed {written} listings.",
    }
