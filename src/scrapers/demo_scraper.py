
"""Demo rental listing scraper for RentWise."""

import asyncio
import re
from pathlib import Path

import pandas as pd

from src.scrapers.playwright_engine import launch_browser, close_browser


def extract_number(value: str) -> int | None:
    """Extract the first numeric value from text."""
    match = re.search(r"\d[\d,]*", value)

    if not match:
        return None

    return int(match.group().replace(",", ""))


async def scrape_demo_listings(
    html_path: str | Path,
) -> pd.DataFrame:
    """Extract rental listings from a local demo HTML page."""

    playwright, browser = await launch_browser()

    try:
        page = await browser.new_page()
        await page.goto(Path(html_path).resolve().as_uri())

        listing_cards = page.locator(".listing-card")
        total_listings = await listing_cards.count()

        extracted_listings = []

        for index in range(total_listings):
            card = listing_cards.nth(index)

            listing = {
                "listing_id": await card.get_attribute("data-listing-id"),
                "source": "demo_scraper",
                "locality": await card.locator(".locality").inner_text(),
                "monthly_rent": extract_number(
                    await card.locator(".rent").inner_text()
                ),
                "area_sqft": extract_number(
                    await card.locator(".area").inner_text()
                ),
                "bedrooms": extract_number(
                    await card.locator(".bedrooms").inner_text()
                ),
                "furnishing": await card.locator(".furnishing").inner_text(),
                "deposit": None,
                "property_type": await card.locator(".property-type").inner_text(),
                "listing_url": await card.locator("a").get_attribute("href"),
                "posted_date": pd.Timestamp.today().strftime("%Y-%m-%d"),
                "city": "Bengaluru",
                "state": "Karnataka",
                "latitude": None,
                "longitude": None,
            }

            extracted_listings.append(listing)

        return pd.DataFrame(extracted_listings)

    finally:
        await close_browser(playwright, browser)


if __name__ == "__main__":
    demo_path = Path("tests/fixtures/rental_listings.html")

    result = asyncio.run(scrape_demo_listings(demo_path))

    print(result.to_string(index=False))
