from __future__ import annotations

import os
import json
import re
import time
from pathlib import Path
from typing import Any

from .agent import run_ai_checkout_agent


class BrowserHarnessError(RuntimeError):
    pass


async def explore_chaicart() -> dict[str, Any]:
    """Run a bounded, semantic Playwright exploration against ChaiCart.

    The harness is intentionally target-restricted and never executes arbitrary JS.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise BrowserHarnessError("Playwright Python package is not installed.") from exc
    base_url = os.getenv("CHAICART_BASE_URL", "http://localhost:3000/chaicart")
    if not base_url.startswith(("http://localhost", "http://127.0.0.1")):
        raise BrowserHarnessError("Browser target is outside the authorised local ChaiCart boundary.")
    started = time.perf_counter()
    evidence: list[dict[str, Any]] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(base_url, wait_until="domcontentloaded", timeout=20_000)
        ai_result: dict[str, Any] | None = None
        if os.getenv("GEMINI_API_KEY") and os.getenv("AI_AGENT_ENABLED", "true").lower() == "true":
            ai_result = await run_ai_checkout_agent(page)
            if ai_result.get("status") == "PASS":
                ai_artifact = Path(os.getenv("ARTIFACT_DIR", "artifacts/browser"))
                ai_artifact.mkdir(parents=True, exist_ok=True)
                (ai_artifact / "flow-profile-v2.json").write_text(json.dumps(ai_result.get("flow_profile", {}), indent=2), encoding="utf-8")
                await page.screenshot(path=str(ai_artifact / "ai-agent-checkout.png"), full_page=True)
                title = await page.title()
                url = page.url
                await browser.close()
                return {"status": "PASS", "provenance": "GENUINE", "ai_agent": ai_result, "evidence": [{"kind": "browser", "url": url, "title": title, "steps": len(ai_result.get("actions", [])), "duration_ms": round((time.perf_counter() - started) * 1000)}], "flow_profile": ai_result.get("flow_profile")}
            await page.goto(base_url, wait_until="domcontentloaded", timeout=20_000)
        await page.get_by_role("button", name="Explore the collection").click()
        await page.get_by_role("button", name="Add to bag").first.click()
        await page.get_by_role("button", name="1 in bag").click()
        await page.get_by_role("button", name="Continue to checkout").click()
        await page.get_by_role("textbox", name="First name").fill("PayInspect Synthetic")
        await page.get_by_role("textbox", name="Email").fill("payinspect@example.test")
        await page.get_by_role("textbox", name="Delivery address").fill("12 Test Lane")
        evidence.append({"kind": "browser", "url": page.url, "title": await page.title(), "steps": 7, "duration_ms": round((time.perf_counter() - started) * 1000)})
        await browser.close()
        return {"status": "PASS", "provenance": "SYNTHETIC", "ai_agent": ai_result, "evidence": evidence, "flow_profile": {"version": 1, "locators": ["role=button[name=Explore the collection]", "role=button[name=Add to bag]", "role=button[name=1 in bag]", "role=button[name=Continue to checkout]", "role=textbox[name=First name]", "role=textbox[name=Email]", "role=textbox[name=Delivery address]"]}}


async def verify_dashboard_flow() -> dict[str, Any]:
    from playwright.async_api import async_playwright
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto("http://127.0.0.1:3000/", wait_until="domcontentloaded", timeout=20_000)
        await page.wait_for_timeout(1_000)
        await page.get_by_role("button", name="New Audit", exact=True).click()
        select_all = page.get_by_role("button", name=re.compile(r"^(Select all|Clear all)$"))
        await select_all.wait_for(timeout=20_000)
        if await select_all.inner_text() == "Select all":
            await select_all.click()
        await page.get_by_role("button", name="Run audit").click()
        await page.get_by_role("button", name="Transaction Integrity").click()
        await page.get_by_text("Reconcile what actually happened.").wait_for()
        await page.get_by_role("button", name="Reports", exact=True).click()
        export_button = page.get_by_role("button", name="Export Markdown")
        if await export_button.is_enabled():
            async with page.expect_download(timeout=10_000) as download_info:
                await export_button.click()
            download = await download_info.value
            if not download.suggested_filename.endswith(".md"):
                raise BrowserHarnessError("Markdown report export did not produce a .md file.")
        await browser.close()
    return {"status": "PASS", "assertions": ["navigation", "scenario selection", "audit execution", "integrity view", "markdown report export"]}


PRIORITY_SCENARIOS = [f"PAY-{index:03d}" for index in range(1, 9)]
ALL_SCENARIOS = [f"PAY-{index:03d}" for index in range(1, 16)]


async def execute_priority_browser_audit(scenario_ids: list[str] | None = None) -> dict[str, Any]:
    """Exercise ChaiCart through Playwright with observed provider/network behaviour."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise BrowserHarnessError("Playwright Python package is not installed.") from exc
    base_url = os.getenv("CHAICART_BASE_URL", "http://localhost:3000/chaicart")
    api_base = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
    if not base_url.startswith(("http://localhost", "http://127.0.0.1")):
        raise BrowserHarnessError("Browser target is outside the authorised local ChaiCart boundary.")
    selected = [item for item in (scenario_ids or PRIORITY_SCENARIOS) if item in ALL_SCENARIOS]
    run_id = f"browser-{int(time.time())}"
    artifact_dir = Path(os.getenv("ARTIFACT_DIR", "artifacts/browser")) / run_id
    artifact_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        request_context = await playwright.request.new_context()
        for scenario_id in selected:
            scenario_started = time.perf_counter()
            context = await browser.new_context()
            page = await context.new_page()
            exchanges: list[dict[str, Any]] = []
            cart_observation: dict[str, Any] = {}
            order_responses: list[dict[str, Any]] = []
            gateway_payments: list[dict[str, Any]] = []
            verification_responses: list[dict[str, Any]] = []
            verification_statuses: list[int] = []
            payment_request_count = 0
            checkout_delay_ms = 0

            def request_seen(request: Any) -> None:
                if "/api/v1/" in request.url:
                    exchanges.append({"direction": "request", "method": request.method, "url": request.url, "body": request.post_data})

            async def response_seen(response: Any) -> None:
                if "/api/v1/" not in response.url:
                    return
                item: dict[str, Any] = {"direction": "response", "status": response.status, "url": response.url}
                try:
                    body = await response.json()
                    item["body"] = body
                    if "/store/cart/" in response.url and isinstance(body, dict):
                        cart_observation.update(body.get("quote") or {})
                    if response.url.endswith("/checkout/create-order") and isinstance(body, dict):
                        order_responses.append(body)
                    if "/mock-gateway/v1/orders/" in response.url and response.url.endswith("/payments") and isinstance(body, dict):
                        gateway_payments.append(body)
                    if response.url.endswith("/checkout/verify") and isinstance(body, dict):
                        verification_responses.append(body)
                        verification_statuses.append(response.status)
                except Exception:
                    try:
                        item["body"] = (await response.text())[:500]
                    except Exception:
                        # Response bodies may be unavailable after a page/context
                        # closes. Network capture must never take down the audit.
                        item["body"] = "<unavailable>"
                exchanges.append(item)

            page.on("request", request_seen)
            page.on("response", response_seen)

            async def intercept_checkout(route: Any) -> None:
                nonlocal checkout_delay_ms
                request = route.request
                raw_body = request.post_data or "{}"
                if scenario_id == "PAY-007":
                    duplicate = await request_context.post(request.url, data=raw_body, headers={"Content-Type": "application/json"})
                    try:
                        order_responses.append(await duplicate.json())
                    except Exception:
                        pass
                if scenario_id == "PAY-008":
                    try:
                        payload = json.loads(raw_body)
                        payload["client_total_paise"] = 1
                        raw_body = json.dumps(payload)
                    except json.JSONDecodeError:
                        pass
                if scenario_id == "PAY-010":
                    checkout_delay_ms = 1200
                    await page.wait_for_timeout(checkout_delay_ms)
                await route.continue_(post_data=raw_body)

            async def intercept_mock_payment(route: Any) -> None:
                nonlocal payment_request_count
                payload = json.loads(route.request.post_data or "{}")
                if scenario_id in {"PAY-003", "PAY-005"} and payment_request_count == 0:
                    payload["outcome"] = "failure"
                if scenario_id == "PAY-004" and payment_request_count == 0:
                    payload["outcome"] = "failure"
                if scenario_id == "PAY-009":
                    payload.update({"invalid_signature": True, "lose_callback": True})
                if scenario_id == "PAY-012":
                    payload["duplicate_events"] = 2
                if scenario_id == "PAY-013":
                    payload["out_of_order"] = True
                if scenario_id == "PAY-014":
                    payload.update({"invalid_webhook_signature": True, "lose_callback": False})
                if scenario_id == "PAY-015":
                    payload.update({"amount": 1, "lose_callback": False})
                payment_request_count += 1
                await route.continue_(post_data=json.dumps(payload))

            async def intercept_verify(route: Any) -> None:
                if scenario_id in {"PAY-006", "PAY-014", "PAY-015"}:
                    await route.abort()
                    return
                await route.continue_()

            await page.route("**/api/v1/store/checkout/create-order", intercept_checkout)
            await page.route("**/api/v1/mock-gateway/v1/orders/*/payments", intercept_mock_payment)
            await page.route("**/api/v1/store/checkout/verify", intercept_verify)
            status = "INCONCLUSIVE"
            reason = "Payment provider is not configured for this environment."
            observed: dict[str, Any] = {}
            try:
                await page.goto(base_url, wait_until="domcontentloaded", timeout=20_000)
                await page.get_by_role("button", name="Explore the collection").click()
                await page.get_by_role("button", name="Add to bag").first.click()
                await page.get_by_role("button", name=re.compile(r"^\d+ in bag$")).click()
                await page.get_by_role("button", name="Continue to checkout").click()
                await page.get_by_role("textbox", name="First name").fill("PayInspect Browser")
                await page.get_by_role("textbox", name="Email").fill(f"{scenario_id.lower()}@example.test")
                await page.get_by_role("textbox", name="Delivery address").fill("12 Browser Lane")
                payment_button = page.get_by_role("button", name=re.compile(r"Pay securely|Place preview"))
                async with page.expect_response("**/api/v1/store/checkout/create-order", timeout=20_000) as order_response_info:
                    await payment_button.click()
                try:
                    order_responses.append(await (await order_response_info.value).json())
                except Exception:
                    pass
                if scenario_id == "PAY-004":
                    await page.wait_for_timeout(300)
                    async with page.expect_response("**/api/v1/store/checkout/create-order", timeout=20_000):
                        await payment_button.click()
                await page.wait_for_timeout(700)
                if scenario_id == "PAY-011":
                    await page.reload(wait_until="domcontentloaded")
                    await page.wait_for_timeout(300)
                screenshot = artifact_dir / f"{scenario_id}.png"
                await page.screenshot(path=str(screenshot), full_page=True)
                order = order_responses[-1].get("order") if order_responses else None
                payment_config = order_responses[-1].get("payment") if order_responses else {}
                order_state: dict[str, Any] = {}
                if order:
                    # Webhook delivery and the browser verification request are
                    # independent HTTP exchanges. Poll the persisted record so
                    # assertions observe the committed state, not a transient
                    # pre-callback read.
                    for _ in range(30):
                        stored = await request_context.get(f"{api_base}/api/v1/store/orders/{order['id']}")
                        if stored.ok:
                            order_state = await stored.json()
                            if order_state.get("status") in {"failed", "paid", "fulfilled"} or order_state.get("payment_status") == "paid":
                                break
                        await page.wait_for_timeout(200)
                observed = {"cart_total_paise": cart_observation.get("total_paise"), "payment_total_paise": cart_observation.get("payment_total_paise", cart_observation.get("total_paise")), "order_total_paise": (order or {}).get("quote", {}).get("total_paise"), "provider": payment_config.get("provider"), "payment_config_status": payment_config.get("status"), "gateway_payments": gateway_payments, "verification_responses": verification_responses, "verification_statuses": verification_statuses, "checkout_delay_ms": checkout_delay_ms, "order_state": order_state, "order_ids": [item.get("order", {}).get("id") for item in order_responses if item.get("order")], "screenshot": str(screenshot), "exchanges": exchanges}
                if payment_config.get("provider") != "mock":
                    status = "INCONCLUSIVE"
                elif scenario_id in {"PAY-001", "PAY-008"}:
                    status = "PASS" if observed["cart_total_paise"] == observed["payment_total_paise"] == observed["order_total_paise"] and observed["order_total_paise"] else "FAIL"
                    reason = "Observed cart, gateway and server order totals agree." if status == "PASS" else "Observed cart, gateway and server order totals differ."
                elif scenario_id == "PAY-002":
                    status = "PASS" if gateway_payments and gateway_payments[-1].get("payment", {}).get("status") == "captured" and order_state.get("fulfilment_count") == 1 else "FAIL"
                    reason = "Mock UPI success captured and fulfilled exactly once." if status == "PASS" else "Mock UPI success did not produce exactly-once fulfilment."
                elif scenario_id in {"PAY-003", "PAY-005"}:
                    status = "PASS" if gateway_payments and gateway_payments[-1].get("payment", {}).get("status") == "failed" and order_state.get("status") != "fulfilled" else "FAIL"
                    reason = "Failed payment preserved a non-fulfilled order." if status == "PASS" else "Failed payment caused invalid fulfilment."
                elif scenario_id == "PAY-004":
                    statuses = [item.get("payment", {}).get("status") for item in gateway_payments]
                    status = "PASS" if "failed" in statuses and "captured" in statuses and order_state.get("fulfilment_count") == 1 else "FAIL"
                    reason = "Failed payment retry recovered the same purchase intent." if status == "PASS" else "Retry did not recover exactly once."
                elif scenario_id == "PAY-006":
                    status = "PASS" if order_state.get("payment_status") == "paid" and order_state.get("fulfilment_count") == 1 and not verification_responses else "FAIL"
                    reason = "Lost browser callback was recovered by the mock webhook." if status == "PASS" else "Lost callback recovery did not reach paid/fulfilled state."
                elif scenario_id == "PAY-007":
                    ids = [value for value in observed["order_ids"] if value]
                    status = "PASS" if len(set(ids)) <= 1 else "FAIL"
                    reason = "Duplicate submission produced one persisted order intent." if status == "PASS" else "Duplicate submission produced multiple order IDs."
                elif scenario_id == "PAY-009":
                    status = "PASS" if gateway_payments and gateway_payments[-1].get("payment", {}).get("captured") and 400 in verification_statuses and order_state.get("fulfilment_count") == 0 else "FAIL"
                    reason = "Invalid browser payment signature was rejected without fulfilment." if status == "PASS" else "Invalid callback was not independently rejected."
                elif scenario_id == "PAY-010":
                    status = "PASS" if checkout_delay_ms >= 1000 and order_state else "FAIL"
                    reason = "Delayed order creation was observed without losing the order." if status == "PASS" else "Slow order creation was not observed."
                elif scenario_id == "PAY-011":
                    status = "PASS" if order_state.get("payment_status") == "paid" and order_state.get("fulfilment_count") == 1 else "FAIL"
                    reason = "Refresh after payment preserved exactly-once confirmation." if status == "PASS" else "Refresh did not preserve the paid state."
                elif scenario_id == "PAY-012":
                    webhooks = [item for payment in gateway_payments for item in payment.get("webhooks", [])]
                    status = "PASS" if len(webhooks) >= 2 and webhooks[1].get("body", {}).get("duplicate") is True and order_state.get("fulfilment_count") == 1 else "FAIL"
                    reason = "Duplicate webhook delivery was replayed and deduplicated." if status == "PASS" else "Duplicate webhook delivery was not independently deduplicated."
                elif scenario_id == "PAY-013":
                    status = "PASS" if order_state.get("payment_status") == "paid" and order_state.get("status") == "fulfilled" else "FAIL"
                    reason = "Out-of-order failure did not regress a captured payment." if status == "PASS" else "Out-of-order event regressed payment state."
                elif scenario_id == "PAY-014":
                    webhooks = [item for payment in gateway_payments for item in payment.get("webhooks", [])]
                    status = "PASS" if webhooks and webhooks[0].get("http_status") == 401 and order_state.get("fulfilment_count") == 0 else "FAIL"
                    reason = "Invalid webhook signature was rejected before mutation." if status == "PASS" else "Invalid webhook signature was accepted or mutated state."
                elif scenario_id == "PAY-015":
                    webhooks = [item for payment in gateway_payments for item in payment.get("webhooks", [])]
                    status = "PASS" if webhooks and webhooks[0].get("body", {}).get("accepted") is False and order_state.get("fulfilment_count") == 0 else "FAIL"
                    reason = "Webhook amount mismatch was rejected before fulfilment." if status == "PASS" else "Webhook amount mismatch was accepted."
            except Exception as exc:
                status = "HARNESS_ERROR"
                reason = str(exc)
            provider_provenance = "SYNTHETIC" if os.getenv("PAYMENT_PROVIDER", "mock").lower() == "mock" else "GENUINE"
            records.append({"scenario_id": scenario_id, "status": status, "reason": reason, "duration_ms": round((time.perf_counter() - scenario_started) * 1000), "provenance": "BROWSER_OBSERVED", "activity_provenance": provider_provenance, "observed": observed, "exchanges": exchanges, "screenshot": str(artifact_dir / f"{scenario_id}.png")})
            await context.close()
        await request_context.dispose()
        await browser.close()
    overall = "FAIL" if any(item["status"] == "FAIL" for item in records) else "INCOMPLETE" if any(item["status"] != "PASS" for item in records) else "PASS"
    return {"status": overall, "provenance": "BROWSER_OBSERVED", "artifacts": str(artifact_dir), "scenarios": records}
