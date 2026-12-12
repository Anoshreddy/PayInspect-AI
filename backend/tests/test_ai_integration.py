import asyncio
import os

import pytest

from app.agent import replay_learned_flow
from app.browser import explore_chaicart


def test_genuine_ai_agent_learns_and_replays_checkout_flow():
    if os.getenv("RUN_AI") != "1":
        pytest.skip("Set RUN_AI=1 with GEMINI_API_KEY and services running for the live AI test.")
    learned = asyncio.run(explore_chaicart())
    assert learned["status"] == "PASS"
    assert learned["provenance"] == "GENUINE"
    assert learned["flow_profile"]["version"] == 2
    assert learned["ai_agent"]["ai_calls"]

    async def replay() -> dict:
        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(os.getenv("CHAICART_BASE_URL", "http://localhost:3000/chaicart"), wait_until="domcontentloaded", timeout=20_000)
            result = await replay_learned_flow(page, learned["flow_profile"])
            await browser.close()
            return result

    replayed = asyncio.run(replay())
    assert replayed["status"] == "PASS"
    assert replayed["ai_calls"] == 0
