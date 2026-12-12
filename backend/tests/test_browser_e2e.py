import asyncio
import os

import pytest

from app.browser import explore_chaicart


@pytest.mark.e2e
def test_real_playwright_chai_cart_flow():
    if os.getenv("RUN_E2E") != "1":
        pytest.skip("Set RUN_E2E=1 with frontend and backend running to execute the browser test.")
    result = asyncio.run(explore_chaicart())
    assert result["status"] == "PASS"
    assert result["flow_profile"]["version"] == 2 if result.get("provenance") == "GENUINE" else result["flow_profile"]["version"] == 1
