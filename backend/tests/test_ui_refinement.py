import asyncio
import os
from pathlib import Path

import pytest


@pytest.mark.e2e
def test_dashboard_history_evidence_and_responsive_presentation():
    if os.getenv("RUN_UI") != "1":
        pytest.skip("Set RUN_UI=1 with local services running for the UI presentation test.")

    async def check() -> None:
        from playwright.async_api import async_playwright

        artifact_dir = Path("artifacts/ui")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        base = os.getenv("UI_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1440, "height": 1000})
            await page.goto(f"{base}/", wait_until="networkidle", timeout=20_000)
            await page.get_by_text("Checkout Reliability Overview").wait_for()
            assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            await page.screenshot(path=str(artifact_dir / "dashboard-light.png"), full_page=True)
            await page.get_by_role("button", name="Audit History", exact=True).click()
            await page.locator("button.link-button").first.click()
            await page.get_by_text("Readable execution record").wait_for()
            assert await page.locator(".scenario-evidence-card").count() > 0
            await page.get_by_text("Raw JSON", exact=True).first.click()
            await page.get_by_role("button", name="Toggle theme").click()
            await page.screenshot(path=str(artifact_dir / "audit-history-dark.png"), full_page=True)
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.goto(f"{base}/", wait_until="networkidle", timeout=20_000)
            assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            await page.screenshot(path=str(artifact_dir / "dashboard-mobile.png"), full_page=True)
            await browser.close()

    asyncio.run(check())
