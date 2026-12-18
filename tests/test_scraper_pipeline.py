
import asyncio
from pathlib import Path

from src.scrapers.demo_scraper import scrape_demo_listings
from src.data_cleaning import clean_listings
from src.data_ingestion import validate_schema


async def main():
    html_path = Path("tests/fixtures/rental_listings.html")

    # Step 1: Scrape listings
    raw_df = await scrape_demo_listings(html_path)

    print("\n--- RAW SCRAPED DATA ---")
    print(raw_df.to_string(index=False))

    # Step 2: Validate schema
    validate_schema(raw_df)

    # Step 3: Clean listings
    cleaned_df = clean_listings(raw_df)

    print("\n--- CLEANED DATA ---")
    print(cleaned_df.to_string(index=False))

    print("\n--- DATA TYPES ---")
    print(cleaned_df.dtypes)

    print("\nTOTAL RAW LISTINGS:", len(raw_df))
    print("TOTAL CLEANED LISTINGS:", len(cleaned_df))


if __name__ == "__main__":
    asyncio.run(main())
