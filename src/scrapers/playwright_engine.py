
from playwright.async_api import async_playwright


async def launch_browser():
    """Initialize Playwright and launch Chromium."""

    playwright = await async_playwright().start()

    browser = await playwright.chromium.launch(
        headless=True
    )

    return playwright, browser


async def close_browser(playwright, browser):
    """Close browser and release Playwright resources."""

    await browser.close()
    await playwright.stop()
