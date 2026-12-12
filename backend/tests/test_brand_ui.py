import asyncio
import os
from pathlib import Path

import pytest


@pytest.mark.e2e
def test_pi02_brand_assets_pages_and_navigation():
    if os.getenv("RUN_BRAND_UI") != "1":
        pytest.skip("Set RUN_BRAND_UI=1 with local services running for brand verification.")

    async def check() -> None:
        from playwright.async_api import async_playwright

        artifact_dir = Path("artifacts/ui")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        base = os.getenv("UI_BASE_URL", "http://127.0.0.1:3000").rstrip("/")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1440, "height": 1000})
            await page.goto(f"{base}/", wait_until="networkidle", timeout=20_000)
            await page.wait_for_function("document.title.length > 0")
            assert await page.title() == "PayInspect AI — Payment Reliability Testing"
            await page.get_by_text("API connected", exact=True).wait_for()
            assert await page.locator('img[src="/brand/svg/logo-primary.svg"]').first.is_visible()
            assert await page.locator(".brand img").first.get_attribute("alt") == "PayInspect AI"
            assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            await page.screenshot(path=str(artifact_dir / "brand-dashboard-light.png"), full_page=True)

            for item in ["Overview", "New Audit", "Audit History", "Scenarios", "Findings", "Transaction Integrity", "Transparency", "Retesting", "Reports", "Evaluation", "Settings"]:
                await page.locator("nav .nav-item").filter(has_text=item).first.click()
                await page.locator(".breadcrumbs strong").filter(has_text=item).wait_for()

            await page.get_by_role("button", name="Overview", exact=True).click()
            await page.get_by_role("button", name="Toggle theme").click()
            assert await page.locator('img[src="/brand/svg/logo-dark.svg"]').first.is_visible()
            await page.screenshot(path=str(artifact_dir / "brand-dashboard-dark.png"), full_page=True)

            await page.goto(f"{base}/docs", wait_until="networkidle", timeout=20_000)
            assert await page.locator('img[src="/brand/svg/logo-primary.svg"]').first.is_visible()
            assert await page.get_by_text("Payment Gateway & Sandbox", exact=True).count() >= 1
            await page.screenshot(path=str(artifact_dir / "brand-docs.png"), full_page=True)

            await page.goto(f"{base}/landing", wait_until="networkidle", timeout=20_000)
            assert await page.locator('img[src="/brand/svg/logo-primary.svg"]').first.is_visible()
            await page.screenshot(path=str(artifact_dir / "brand-landing.png"), full_page=True)

            for asset in ["/icon.svg", "/favicon.ico", "/app-icon-192.png", "/app-icon-512.png", "/manifest.webmanifest"]:
                response = await page.request.get(f"{base}{asset}")
                assert response.ok, f"{asset} returned {response.status}"

            await page.set_viewport_size({"width": 390, "height": 844})
            await page.goto(f"{base}/", wait_until="networkidle", timeout=20_000)
            assert await page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
            await page.screenshot(path=str(artifact_dir / "brand-dashboard-mobile.png"), full_page=True)
            await browser.close()

    asyncio.run(check())
