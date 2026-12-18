
import asyncio

from src.scrapers.playwright_engine import (
    launch_browser,
    close_browser,
)


async def main():

    playwright, browser = await launch_browser()

    try:
        page = await browser.new_page()

        await page.goto(
            "https://example.com",
            wait_until="domcontentloaded"
        )

        title = await page.title()

        print("Browser launched successfully!")
        print("Page title:", title)

    finally:
        await close_browser(playwright, browser)


if __name__ == "__main__":
    asyncio.run(main())
