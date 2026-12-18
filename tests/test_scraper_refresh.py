
from src.scrapers.scraper_pipeline import refresh_listings

result = refresh_listings()

print("\n--- SCRAPER REFRESH SUMMARY ---")
print("Status:", result["status"])
print("Scraped:", result["scraped"])
print("Written:", result["written"])
print("Message:", result["message"])
