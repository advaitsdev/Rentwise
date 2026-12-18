
import asyncio
from pathlib import Path

from src.scrapers.demo_scraper import scrape_demo_listings
from src.data_cleaning import clean_listings
from src.data_ingestion import validate_schema
from src.database import upsert_listings, load_all_listings


async def main():
    html_path = Path("tests/fixtures/rental_listings.html")

    # Scrape
    raw_df = await scrape_demo_listings(html_path)

    # Validate
    validate_schema(raw_df)

    # Clean
    cleaned_df = clean_listings(raw_df)

    # Persist
    rows_written = upsert_listings(cleaned_df)

    # Read back from SQLite
    stored_df = load_all_listings()

    print("\nROWS WRITTEN:", rows_written)
    print("TOTAL DATABASE LISTINGS:", len(stored_df))

    print("\n--- DATABASE RECORDS ---")
    print(
        stored_df[
            ["listing_id", "locality", "monthly_rent", "area_sqft", "bedrooms"]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    asyncio.run(main())
