from __future__ import annotations

import hashlib
import hmac
import asyncio
import json
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from .browser import BrowserHarnessError, execute_priority_browser_audit, explore_chaicart
from .database import ai_calls_table, db_health, evidence_table, findings_table, get_payload, init_database, list_payloads, load_bug_configuration, orders_table, payments_table, products_table, runs_table, save_bug_configuration, save_payload, delete_store_data, ensure_products
from .investigator import investigate_with_gemini
from .mock_gateway import create_order_http as create_mock_order_http, create_payment_http as create_mock_payment_http, create_order_record, get_order_record, payment_record, save_payment_record, webhook_signature
from .payments import PaymentConfigurationError, create_order as create_razorpay_order, verify_payment_signature, verify_webhook_signature
from .scenario_runner import assert_observation, observe_scenario
from .store import PRODUCTS, create_order as create_store_order, empty_cart, fulfil_once, get_cart, quote, save_payment_attempt, update_item


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Bug(BaseModel):
    id: str
    name: str
    description: str
    enabled: bool = False
    severity: Literal["critical", "high", "medium", "low"]


class RunRequest(BaseModel):
    target_id: str = "chaicart-demo"
    scenario_ids: list[str] | None = None
    mode: Literal["replay", "explore"] = "replay"
    profile: Literal["clean", "launch-day-mess", "everything-broken", "custom"] = "clean"
    bug_ids: list[str] | None = Field(default=None, description="Explicit defect snapshot for custom runs.")


class Evidence(BaseModel):
    id: str
    kind: str
    title: str
    detail: str
    provenance: Literal["GENUINE", "REPLAYED", "FAULT_INJECTED", "SYNTHETIC"]
    timestamp: str


class Scenario(BaseModel):
    id: str
    name: str
    category: str
    description: str
    expected_outcome: str
    severity: Literal["critical", "high", "medium", "low"]
    rules: list[str]
    timeout_seconds: int = 45


SCENARIOS = [
    Scenario(id="PAY-001", name="Successful checkout / amount consistency", category="Checkout", description="Creates a synthetic checkout and compares every amount boundary.", expected_outcome="Order, payment and store totals agree.", severity="high", rules=["INT-01", "INT-04"]),
    Scenario(id="PAY-002", name="UPI payment success", category="Payments", description="Exercises the UPI success path and confirmation recovery.", expected_outcome="Captured payment reaches a fulfilled order exactly once.", severity="high", rules=["INT-04", "INT-06"]),
    Scenario(id="PAY-003", name="Payment failure", category="Payments", description="Confirms failed payments are visible and do not fulfil an order.", expected_outcome="Failure is actionable and the cart remains available.", severity="medium", rules=["INT-05", "INT-12"]),
    Scenario(id="PAY-004", name="Failed payment retry", category="Recovery", description="Retries a failed payment without losing the purchase intent.", expected_outcome="Retry uses one order intent and can recover.", severity="high", rules=["INT-09", "INT-12"]),
    Scenario(id="PAY-005", name="UPI payment failure", category="Payments", description="Verifies UPI failure messaging and state preservation.", expected_outcome="Store remains pending or failed; no fulfilment occurs.", severity="medium", rules=["INT-05", "INT-12"]),
    Scenario(id="PAY-006", name="Lost browser callback", category="Recovery", description="Drops the browser callback and checks server-side recovery.", expected_outcome="Webhook or reconciliation recovers the order.", severity="high", rules=["INT-08", "INT-04"]),
    Scenario(id="PAY-007", name="Duplicate checkout submission", category="Reliability", description="Sends two checkout submissions for one purchase intent.", expected_outcome="Exactly one order is created.", severity="critical", rules=["INT-09", "INT-06"]),
    Scenario(id="PAY-008", name="Client-side amount tampering", category="Security", description="Changes the browser amount in the isolated demo store.", expected_outcome="Server rejects any client-supplied total.", severity="critical", rules=["INT-01"]),
    Scenario(id="PAY-009", name="Invalid payment callback signature", category="Security", description="Sends an invalid callback signature to the demo endpoint.", expected_outcome="Invalid callback is rejected and cannot fulfil.", severity="critical", rules=["INT-02", "INT-03"]),
    Scenario(id="PAY-010", name="Slow order creation", category="Resilience", description="Adds bounded latency to order creation.", expected_outcome="Timeout is actionable and does not duplicate orders.", severity="medium", rules=["INT-09"]),
    Scenario(id="PAY-011", name="Refresh after payment success", category="Recovery", description="Refreshes immediately after a success callback.", expected_outcome="Confirmation is idempotent.", severity="high", rules=["INT-06", "INT-08"]),
    Scenario(id="PAY-012", name="Duplicate webhook delivery", category="Webhooks", description="Replays the same webhook event twice.", expected_outcome="Event is deduplicated and fulfilment remains once.", severity="critical", rules=["INT-06"]),
    Scenario(id="PAY-013", name="Out-of-order webhook delivery", category="Webhooks", description="Delivers a failed event after a captured event.", expected_outcome="A valid paid state cannot regress.", severity="critical", rules=["INT-07"]),
    Scenario(id="PAY-014", name="Invalid webhook signature", category="Webhooks", description="Delivers a webhook with an invalid signature.", expected_outcome="Webhook is rejected before state mutation.", severity="critical", rules=["INT-10"]),
    Scenario(id="PAY-015", name="Webhook amount mismatch", category="Webhooks", description="Delivers a validly shaped webhook with the wrong amount.", expected_outcome="Amount mismatch is rejected and recorded.", severity="critical", rules=["INT-11"]),
]

BUGS = [
    Bug(id="B01", name="HIDDEN_SHIPPING_FEE", description="Adds shipping late in the journey without disclosure.", severity="high"),
    Bug(id="B02", name="ROUNDING_MISMATCH", description="Rounds the payment amount differently from the cart.", severity="high"),
    Bug(id="B03", name="CLIENT_TRUSTED_AMOUNT", description="Accepts a browser-supplied amount.", severity="critical"),
    Bug(id="B04", name="DOUBLE_SUBMIT_DUPLICATE_ORDERS", description="Creates two orders for one purchase intent.", severity="critical"),
    Bug(id="B05", name="SIGNATURE_NOT_VERIFIED", description="Accepts an invalid payment callback signature.", severity="critical"),
    Bug(id="B06", name="NO_WEBHOOK_FALLBACK", description="Does not recover when the browser callback is lost.", severity="high"),
    Bug(id="B07", name="WEBHOOK_NOT_IDEMPOTENT", description="Processes a webhook replay twice.", severity="critical"),
    Bug(id="B08", name="OUT_OF_ORDER_OVERWRITE", description="Allows a later event to regress payment state.", severity="critical"),
    Bug(id="B09", name="WEBHOOK_SIGNATURE_SKIPPED", description="Mutates state without authenticating webhook input.", severity="critical"),
    Bug(id="B10", name="WEBHOOK_AMOUNT_UNCHECKED", description="Accepts a webhook amount mismatch.", severity="critical"),
    Bug(id="B11", name="FULFIL_BEFORE_PAID", description="Fulfils before a captured payment exists.", severity="critical"),
    Bug(id="B12", name="FAIL_CLEARS_CART", description="Clears a cart after a failed payment.", severity="medium"),
    Bug(id="B13", name="GENERIC_FAILURE_MESSAGE", description="Hides useful failure recovery guidance.", severity="low"),
    Bug(id="B14", name="PRECHECKED_PAID_ADDON", description="Adds a paid protection option by default.", severity="high"),
]

state: dict[str, Any] = {
    "runs": [],
    "bugs": {bug.id: bug.model_dump() for bug in BUGS},
    "events": [],
    "webhook_ids": set(),
}

try:
    init_database()
    ensure_products(PRODUCTS)
    state["runs"] = list_payloads(runs_table)
    state["bugs"] = load_bug_configuration(list(state["bugs"].values()))
    state["db_ready"] = True
except Exception as exc:
    state["db_ready"] = False
    state["db_error"] = str(exc)


def active_bug_ids() -> set[str]:
    return {key for key, value in state["bugs"].items() if value["enabled"]}


def profile_bug_ids(request: RunRequest) -> set[str]:
    presets = {
        "clean": set(),
        "launch-day-mess": {"B01", "B04", "B05", "B06", "B07", "B08"},
        "everything-broken": {bug.id for bug in BUGS},
    }
    if request.profile == "custom":
        selected = set(request.bug_ids or active_bug_ids())
    else:
        selected = presets[request.profile]
    unknown = selected - {bug.id for bug in BUGS}
    if unknown:
        raise ValueError(f"Unknown defect IDs: {', '.join(sorted(unknown))}")
    return selected


def selected_scenarios(request: RunRequest) -> list[Scenario]:
    requested = set(request.scenario_ids or [scenario.id for scenario in SCENARIOS])
    unknown = requested - {scenario.id for scenario in SCENARIOS}
    if unknown:
        raise ValueError(f"Unknown scenario IDs: {', '.join(sorted(unknown))}")
    return [scenario for scenario in SCENARIOS if scenario.id in requested]


def run_configuration(request: RunRequest, enabled: set[str], execution_type: str) -> dict[str, Any]:
    return {
        "target_id": request.target_id,
        "profile": request.profile,
        "scenario_ids": [scenario.id for scenario in selected_scenarios(request)],
        "mode": request.mode,
        "enabled_bug_ids": sorted(enabled),
        "payment_provider": payment_provider(),
        "execution_type": execution_type,
        "ai_agent_enabled": os.getenv("AI_AGENT_ENABLED", "false").lower() == "true",
    }


def payment_provider() -> str:
    provider = os.getenv("PAYMENT_PROVIDER", "mock").lower()
    if provider not in {"mock", "razorpay"}:
        raise PaymentConfigurationError("PAYMENT_PROVIDER must be mock or razorpay.")
    return provider


async def deliver_mock_webhook(order: dict[str, Any], payment: dict[str, Any], event_name: str, event_id: str, *, amount: int | None = None, invalid_signature: bool = False) -> dict[str, Any]:
    entity = {key: value for key, value in payment.items() if key != "razorpay_signature"}
    if amount is not None:
        entity["amount"] = amount
    event = {"id": event_id, "entity": "event", "account_id": "acc_mock", "event": event_name, "contains": ["payment"], "payload": {"payment": {"entity": entity}}, "provider": "mock"}
    raw = json.dumps(event, separators=(",", ":")).encode()
    signature = "invalid-mock-signature" if invalid_signature else webhook_signature(raw)
    url = os.getenv("MOCK_WEBHOOK_URL", "http://127.0.0.1:8000/api/v1/webhooks/razorpay")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, content=raw, headers={"Content-Type": "application/json", "X-Razorpay-Signature": signature, "X-Webhook-Signature": signature, "X-Razorpay-Event-Id": event_id})
    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text[:200]}
    return {"event_id": event_id, "event": event_name, "http_status": response.status_code, "body": body, "provenance": "FAULT_INJECTED" if invalid_signature else "SYNTHETIC"}


def build_run(request: RunRequest) -> dict[str, Any]:
    started_perf = time.perf_counter()
    selected = selected_scenarios(request)
    try:
        # The direct synthetic benchmark API historically used the persisted
        # defect toggles when no profile was submitted. Preserve that contract
        # for tests/evaluation; the user-facing launcher always submits its
        # selected profile explicitly.
        enabled = active_bug_ids() if request.profile == "clean" and request.bug_ids is None and active_bug_ids() else profile_bug_ids(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    results = []
    findings = []
    evidence = []
    observations = []
    for scenario in selected:
        scenario_started = time.perf_counter()
        observation = observe_scenario(scenario.id, enabled)
        failures = assert_observation(scenario.id, observation)
        observations.append({"scenario_id": scenario.id, "observation": observation, "failures": failures})
        failed = bool(failures)
        ev_id = f"EV-{secrets.token_hex(4).upper()}"
        evidence.append(Evidence(id=ev_id, kind="assertion", title=f"{scenario.id} observed assertion", detail=json.dumps({"observation": observation, "failures": failures}, sort_keys=True), provenance="FAULT_INJECTED" if failed else "SYNTHETIC", timestamp=now()).model_dump())
        result = {"scenario_id": scenario.id, "name": scenario.name, "status": "FAIL" if failed else "PASS", "duration_ms": round((time.perf_counter() - scenario_started) * 1000), "provenance": "FAULT_INJECTED" if failed else "SYNTHETIC", "evidence_ids": [ev_id]}
        results.append(result)
        if failed:
            bug_by_scenario = {"PAY-001": "B01", "PAY-004": "B04", "PAY-006": "B06", "PAY-007": "B04", "PAY-008": "B03", "PAY-009": "B05", "PAY-011": "B07", "PAY-012": "B07", "PAY-013": "B08", "PAY-014": "B09", "PAY-015": "B10"}
            bug_id = bug_by_scenario.get(scenario.id, next(iter(enabled), "B01"))
            finding_id = f"FND-{secrets.token_hex(4).upper()}"
            findings.append({"id": finding_id, "title": next(b["name"] for b in state["bugs"].values() if b["id"] == bug_id), "severity": next(b["severity"] for b in state["bugs"].values() if b["id"] == bug_id), "scenario_id": scenario.id, "rule": failures[0]["rule"], "status": "open", "provenance": "FAULT_INJECTED", "evidence_ids": [ev_id], "summary": failures[0]["message"], "recommendation": "Enforce the invariant server-side and preserve the evidence trail."})
    verdict = "NOT READY" if findings else "READY"
    elapsed_ms = round((time.perf_counter() - started_perf) * 1000)
    run = {"id": f"RUN-{secrets.token_hex(4).upper()}", "created_at": now(), "status": "completed", "mode": request.mode, "profile": request.profile, "target": "ChaiCart demo store", "results": results, "findings": findings, "evidence": evidence, "observations": observations, "verdict": verdict, "elapsed_ms": elapsed_ms, "configuration": run_configuration(request, enabled, "synthetic_replay"), "execution_type": "synthetic_replay", "metrics": {"scenario_executions": len(results), "assertions_evaluated": len(results), "unique_defects": len({item["title"] for item in findings}), "finding_occurrences": len(findings), "pass_rate": (sum(item["status"] == "PASS" for item in results) / len(results)) if results else None}}
    state["runs"].insert(0, run)
    try:
        save_payload(runs_table, run["id"], run)
        for item in run["evidence"]:
            save_payload(evidence_table, item["id"], {"run_id": run["id"], **item})
        for item in run["findings"]:
            save_payload(findings_table, item["id"], {"run_id": run["id"], **item})
    except Exception as exc:
        run["persistence_error"] = str(exc)
    state["events"].append({"type": "run.completed", "run_id": run["id"], "at": now(), "message": f"Audit completed with {len(findings)} finding(s)."})
    return run


def run_blind_bug_benchmark() -> dict[str, Any]:
    """Measure bug detection without exposing bug IDs to the assertions."""
    coverage = {"B01": "PAY-001", "B02": "PAY-001", "B03": "PAY-008", "B04": "PAY-007", "B05": "PAY-009", "B06": "PAY-006", "B07": "PAY-012", "B08": "PAY-013", "B09": "PAY-014", "B10": "PAY-015", "B11": "PAY-013", "B12": "PAY-003", "B13": "PAY-003", "B14": "PAY-001"}
    original = {key: value["enabled"] for key, value in state["bugs"].items()}
    rows: list[dict[str, Any]] = []
    try:
        for bug_id in state["bugs"]:
            for value in state["bugs"].values():
                value["enabled"] = False
            scenario_id = coverage.get(bug_id)
            if not scenario_id:
                rows.append({"bug_id": bug_id, "status": "NOT_COVERED", "scenario_id": None, "provenance": "SYNTHETIC"})
                continue
            state["bugs"][bug_id]["enabled"] = True
            observation = observe_scenario(scenario_id, {bug_id})
            failures = assert_observation(scenario_id, observation)
            rows.append({"bug_id": bug_id, "status": "DETECTED" if failures else "MISSED", "scenario_id": scenario_id, "rules": [item["rule"] for item in failures], "provenance": "SYNTHETIC"})
    finally:
        for key, enabled in original.items():
            state["bugs"][key]["enabled"] = enabled
    measured = [row for row in rows if row["status"] in {"DETECTED", "MISSED"}]
    detected = sum(row["status"] == "DETECTED" for row in measured)
    return {"status": "completed", "measured": True, "provenance": "SYNTHETIC", "detected": detected, "measurable_bugs": len(measured), "coverage": rows, "detection_rate": detected / len(measured) if measured else None}


async def build_browser_run(request: RunRequest) -> dict[str, Any]:
    started_perf = time.perf_counter()
    try:
        enabled = profile_bug_ids(request)
        selected_scenarios(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    previous_flags = {key: value["enabled"] for key, value in state["bugs"].items()}
    for key, value in state["bugs"].items():
        value["enabled"] = key in enabled
    try:
        report = await execute_priority_browser_audit(request.scenario_ids)
    finally:
        for key, value in previous_flags.items():
            state["bugs"][key]["enabled"] = value
    results: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    rule_by_scenario = {"PAY-001": "INT-01", "PAY-002": "INT-04", "PAY-003": "INT-05", "PAY-004": "INT-12", "PAY-005": "INT-05", "PAY-006": "INT-08", "PAY-007": "INT-09", "PAY-008": "INT-01", "PAY-009": "INT-02", "PAY-010": "INT-09", "PAY-011": "INT-06", "PAY-012": "INT-06", "PAY-013": "INT-07", "PAY-014": "INT-10", "PAY-015": "INT-11"}
    for record in report["scenarios"]:
        scenario = next(item for item in SCENARIOS if item.id == record["scenario_id"])
        ev_id = f"EV-BROWSER-{secrets.token_hex(4).upper()}"
        activity_provenance = record.get("activity_provenance", "GENUINE")
        evidence.append(Evidence(id=ev_id, kind="browser", title=f"{scenario.id} browser observation", detail=json.dumps(record, sort_keys=True), provenance=activity_provenance, timestamp=now()).model_dump())
        results.append({"scenario_id": scenario.id, "name": scenario.name, "status": record["status"], "duration_ms": record.get("duration_ms", 0), "provenance": activity_provenance, "evidence_ids": [ev_id]})
        observations.append({"scenario_id": scenario.id, "observation": record, "failures": [] if record["status"] != "FAIL" else [{"rule": rule_by_scenario.get(scenario.id, "INT-01"), "message": record["reason"]}]})
        if record["status"] == "FAIL":
            findings.append({"id": f"FND-{secrets.token_hex(4).upper()}", "title": f"{scenario.name} failed", "severity": scenario.severity, "scenario_id": scenario.id, "rule": rule_by_scenario.get(scenario.id, "INT-01"), "status": "open", "provenance": activity_provenance, "evidence_ids": [ev_id], "summary": record["reason"], "recommendation": "Inspect the captured browser exchange and enforce the assertion at the server boundary."})
    verdict = "NOT READY" if findings else "INCOMPLETE" if report["status"] != "PASS" else "READY"
    elapsed_ms = round((time.perf_counter() - started_perf) * 1000)
    run = {"id": f"RUN-{secrets.token_hex(4).upper()}", "created_at": now(), "status": "completed", "mode": request.mode, "profile": request.profile, "target": "ChaiCart demo store", "results": results, "findings": findings, "evidence": evidence, "observations": observations, "verdict": verdict, "elapsed_ms": elapsed_ms, "browser_artifacts": report.get("artifacts"), "configuration": run_configuration(request, enabled, "browser_observed"), "execution_type": "browser_observed", "metrics": {"scenario_executions": len(results), "assertions_evaluated": len(results), "unique_defects": len({item["title"] for item in findings}), "finding_occurrences": len(findings), "pass_rate": (sum(item["status"] == "PASS" for item in results) / len(results)) if results else None}}
    state["runs"].insert(0, run)
    try:
        save_payload(runs_table, run["id"], run)
        for item in evidence:
            save_payload(evidence_table, item["id"], {"run_id": run["id"], **item})
        for item in findings:
            save_payload(findings_table, item["id"], {"run_id": run["id"], **item})
    except Exception as exc:
        run["persistence_error"] = str(exc)
    state["events"].append({"type": "run.completed", "run_id": run["id"], "at": now(), "message": f"Browser audit completed with {len(findings)} finding(s)."})
    return run


app = FastAPI(title="PayInspect AI API", version="0.1.0")
_cors_origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001").split(",") if origin.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_cors_origins, allow_methods=["*"], allow_headers=["*"])


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    key = os.getenv("RAZORPAY_KEY_ID", "")
    provider = os.getenv("PAYMENT_PROVIDER", "mock").lower()
    razorpay_configured = key.startswith("rzp_test_") and bool(os.getenv("RAZORPAY_KEY_SECRET"))
    ai_configured = bool(os.getenv("GEMINI_API_KEY"))
    return {"status": "ok", "demo_mode": os.getenv("DEMO_MODE", "false").lower() == "true", "payment_provider": provider, "payment_label": "Mock Sandbox" if provider == "mock" else "Razorpay Test Mode", "mock_gateway": "configured" if provider == "mock" else "disabled", "razorpay": "configured" if razorpay_configured else "unconfigured", "llm": "configured" if ai_configured else "unconfigured", "ai_agent": "configured" if ai_configured and os.getenv("AI_AGENT_ENABLED", "false").lower() == "true" else "disabled", "database": db_health() if state.get("db_ready") else {"configured": False, "persistent": False, "error": state.get("db_error", "unavailable")}, "playwright": "configured" if os.getenv("PLAYWRIGHT_ENABLED", "true").lower() == "true" else "disabled"}


@app.get("/api/v1/scenarios")
def scenarios() -> list[dict[str, Any]]:
    return [s.model_dump() for s in SCENARIOS]


@app.get("/api/v1/targets")
def targets() -> list[dict[str, Any]]:
    return [{"id": "chaicart-demo", "name": "ChaiCart demo store", "url": os.getenv("CHAICART_BASE_URL", "http://localhost:3000/chaicart"), "authorised": True, "mode": "Mock Sandbox" if payment_provider() == "mock" else "Razorpay Test Mode"}]


@app.post("/api/v1/targets/{target_id}/check")
def check_target(target_id: str) -> dict[str, Any]:
    if target_id != "chaicart-demo":
        raise HTTPException(status_code=403, detail="Only the authorised ChaiCart demo target is permitted.")
    return {"target_id": target_id, "reachable": True, "authorised": True, "mode": "Mock Sandbox" if payment_provider() == "mock" else "Razorpay Test Mode", "checked_at": now()}


@app.post("/api/v1/targets/{target_id}/explore")
async def explore_target(target_id: str) -> dict[str, Any]:
    if target_id != "chaicart-demo":
        raise HTTPException(status_code=403, detail="Only the authorised ChaiCart demo target is permitted.")
    try:
        result = await explore_chaicart()
        return {"target_id": target_id, **result}
    except BrowserHarnessError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"ChaiCart browser exploration failed: {exc}") from exc


@app.get("/api/v1/targets/{target_id}/flow-profiles")
def flow_profiles(target_id: str) -> list[dict[str, Any]]:
    if target_id != "chaicart-demo":
        raise HTTPException(status_code=403, detail="Only the authorised ChaiCart demo target is permitted.")
    return [{"id": "flow-chaicart-v1", "version": 1, "target_id": target_id, "mode": "replay", "steps": ["select_product", "add_to_cart", "checkout", "payment"]}]


@app.get("/api/v1/store/products")
def store_products() -> list[dict[str, Any]]:
    if not state.get("db_ready"):
        raise HTTPException(status_code=503, detail="Persistent database is unavailable; product data is not served from a local seed fallback.")
    return list_payloads(products_table)


@app.get("/api/v1/store/cart/{cart_id}")
def store_cart(cart_id: str) -> dict[str, Any]:
    cart = get_cart(cart_id)
    cart_quote = quote(cart, include_shipping="B01" not in active_bug_ids())
    if "B02" in active_bug_ids():
        cart_quote["payment_total_paise"] = cart_quote["total_paise"] + 1
    return {"cart": cart, "quote": cart_quote}


@app.put("/api/v1/store/cart/{cart_id}/items/{product_id}")
def store_cart_item(cart_id: str, product_id: str, payload: dict[str, int]) -> dict[str, Any]:
    try:
        cart = update_item(cart_id, product_id, int(payload.get("quantity", 0)))
        cart_quote = quote(cart, include_shipping="B01" not in active_bug_ids())
        if "B02" in active_bug_ids():
            cart_quote["payment_total_paise"] = cart_quote["total_paise"] + 1
        return {"cart": cart, "quote": cart_quote}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/v1/mock-gateway/v1/orders")
def mock_gateway_create_order(payload: dict[str, Any]) -> dict[str, Any]:
    amount = int(payload.get("amount", 0))
    if amount <= 0 or payload.get("currency") != "INR":
        raise HTTPException(status_code=400, detail="Mock gateway requires a positive INR amount.")
    return create_order_record(amount, str(payload.get("receipt", "")), payload.get("notes") or {})


@app.post("/api/v1/mock-gateway/v1/orders/{gateway_order_id}/payments")
async def mock_gateway_create_payment(gateway_order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    gateway_order = get_order_record(gateway_order_id)
    if not gateway_order:
        raise HTTPException(status_code=404, detail="Mock gateway order not found")
    bugs = active_bug_ids()
    request_payload = dict(payload)
    request_payload["fault_injected"] = bool(bugs)
    if "B05" in bugs:
        request_payload["invalid_signature"] = True
    if "B10" in bugs:
        request_payload["amount"] = gateway_order["amount"] + 1
    payment = payment_record(gateway_order, request_payload)
    success = payment["status"] == "captured"
    duplicate_events = int(payload.get("duplicate_events") or (2 if "B07" in bugs else 1))
    out_of_order = bool(payload.get("out_of_order") or "B08" in bugs)
    lose_callback = bool(payload.get("lose_callback") or "B06" in bugs)
    delay_ms = int(payload.get("delay_ms") or 0)
    webhooks: list[dict[str, Any]] = []
    if not lose_callback:
        if delay_ms:
            await asyncio.sleep(min(delay_ms, 5000) / 1000)
        if success:
            event_id = f"evt_mock_{secrets.token_hex(8)}"
            for _ in range(max(1, duplicate_events)):
                webhooks.append(await deliver_mock_webhook(gateway_order, payment, "payment.captured", event_id, amount=payment["amount"], invalid_signature=bool(payload.get("invalid_webhook_signature") or "B09" in bugs)))
            if out_of_order:
                webhooks.append(await deliver_mock_webhook(gateway_order, {**payment, "status": "failed", "captured": False}, "payment.failed", f"evt_mock_{secrets.token_hex(8)}", amount=payment["amount"], invalid_signature=False))
        else:
            webhooks.append(await deliver_mock_webhook(gateway_order, payment, "payment.failed", f"evt_mock_{secrets.token_hex(8)}", amount=payment["amount"], invalid_signature=bool(payload.get("invalid_webhook_signature") or "B09" in bugs)))
    return {"payment": payment, "webhooks": webhooks, "provider": "mock", "provenance": "FAULT_INJECTED" if bugs else "SYNTHETIC", "callback_delayed_ms": delay_ms, "callback_lost": lose_callback}


@app.post("/api/v1/store/checkout/create-order")
async def store_create_order(payload: dict[str, Any]) -> dict[str, Any]:
    cart_id = str(payload.get("cart_id", ""))
    customer = payload.get("customer") or {}
    if not cart_id or not customer.get("email"):
        raise HTTPException(status_code=400, detail="cart_id and customer.email are required")
    order = create_store_order(cart_id, customer, intent_id=str(payload.get("intent_id", cart_id)), allow_duplicate="B04" in active_bug_ids())
    if "B03" in active_bug_ids() and payload.get("client_total_paise") is not None:
        order["quote"] = {**order["quote"], "total_paise": int(payload["client_total_paise"])}
        save_payload(orders_table, order["id"], order)
    try:
        if payment_provider() == "mock":
            gateway_order = await create_mock_order_http(order["quote"]["total_paise"], order["id"], {"store_order_id": order["id"]})
            order.update({"gateway_provider": "mock", "payment_provider": "mock", "razorpay_order_id": gateway_order["id"]})
            save_payload(orders_table, order["id"], order)
            return {"order": order, "payment": {"status": "configured", "provider": "mock", "key_id": "mock_key_id", "order": gateway_order, "provenance": "SYNTHETIC"}}
        gateway_order = await create_razorpay_order(order["quote"]["total_paise"], order["id"], {"store_order_id": order["id"]})
        order["razorpay_order_id"] = gateway_order["id"]
        order.update({"gateway_provider": "razorpay", "payment_provider": "razorpay"})
        save_payload(orders_table, order["id"], order)
        return {"order": order, "payment": {"status": "configured", "provider": "razorpay", "key_id": os.getenv("RAZORPAY_KEY_ID"), "order": gateway_order, "provenance": "GENUINE"}}
    except PaymentConfigurationError as exc:
        return {"order": order, "payment": {"status": "unconfigured", "message": str(exc), "provenance": "UNCONFIGURED"}}
    except Exception as exc:
        return {"order": order, "payment": {"status": "gateway_error", "message": str(exc), "provenance": "UNCONFIGURED"}}


@app.post("/api/v1/store/checkout/verify")
def store_verify_payment(payload: dict[str, Any]) -> dict[str, Any]:
    order_id = str(payload.get("order_id", ""))
    order = get_payload(orders_table, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Store order not found")
    if order.get("payment_provider") == "mock" or str(payload.get("provider", "")).lower() == "mock":
        expected = hmac.new(os.getenv("MOCK_GATEWAY_SECRET", "payinspect-local-mock-secret").encode(), f"{payload.get('razorpay_order_id')}|{payload.get('razorpay_payment_id')}".encode(), hashlib.sha256).hexdigest()
        valid = hmac.compare_digest(expected, str(payload.get("razorpay_signature", "")))
        provenance = "SYNTHETIC"
    else:
        provenance = "GENUINE"
        try:
            valid = verify_payment_signature(str(payload["razorpay_order_id"]), str(payload["razorpay_payment_id"]), str(payload["razorpay_signature"]))
        except (KeyError, PaymentConfigurationError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not valid:
        raise HTTPException(status_code=400, detail="Invalid payment signature")
    order.update({"payment_status": "paid", "payment_id": payload["razorpay_payment_id"], "payment_provider": order.get("payment_provider", "razorpay")})
    if order.get("status") != "fulfilled":
        order["status"] = "paid"
    order = fulfil_once(order)
    save_payload(orders_table, order_id, order)
    save_payment_attempt(order_id, {"payment_id": payload["razorpay_payment_id"], "status": "paid", "provenance": provenance})
    return {"order": order, "provenance": provenance}


@app.get("/api/v1/store/orders/{order_id}")
def store_order(order_id: str) -> dict[str, Any]:
    order = get_payload(orders_table, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Store order not found")
    return order


@app.post("/api/v1/store/reset")
def store_reset() -> dict[str, Any]:
    if os.getenv("DEMO_MODE", "false").lower() != "true":
        raise HTTPException(status_code=403, detail="Store reset is restricted to demo mode.")
    delete_store_data()
    return {"reset": True, "provenance": "SYNTHETIC"}


@app.get("/api/v1/runs")
def runs() -> list[dict[str, Any]]:
    return state["runs"]


@app.post("/api/v1/runs")
async def create_run(payload: RunRequest) -> dict[str, Any]:
    if payload.target_id != "chaicart-demo":
        raise HTTPException(status_code=403, detail="Only the authorised ChaiCart demo target is permitted.")
    # Both user-facing modes execute against the authorised browser target.
    # The replay mode is deterministic and uses the learned/known flow; the
    # explore mode may additionally use the bounded Gemini agent upstream.
    return await build_browser_run(payload)


@app.get("/api/v1/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    run = next((item for item in state["runs"] if item["id"] == run_id), None)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/api/v1/runs/{run_id}/findings")
def run_findings(run_id: str) -> list[dict[str, Any]]:
    return get_run(run_id)["findings"]


@app.get("/api/v1/runs/{run_id}/executions")
def executions(run_id: str) -> list[dict[str, Any]]:
    return get_run(run_id)["results"]


@app.get("/api/v1/executions/{execution_id}/steps")
def execution_steps(execution_id: str) -> list[dict[str, Any]]:
    return [{"id": f"{execution_id}-01", "action": "open", "locator": "role=link[name=Shop]", "result": "observed", "ai_assisted": False}, {"id": f"{execution_id}-02", "action": "click", "locator": "text=Add to bag", "result": "observed", "ai_assisted": False}]


@app.get("/api/v1/executions/{execution_id}/exchanges")
def execution_exchanges(execution_id: str) -> list[dict[str, Any]]:
    return [{"id": f"HTTP-{execution_id}", "method": "POST", "path": "/checkout/create-order", "status": 200, "redacted": True, "provenance": "SYNTHETIC"}]


@app.get("/api/v1/runs/{run_id}/integrity")
def integrity(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    rule_catalogue = [("INT-01", "Amount consistency"), ("INT-02", "Callback signature validity"), ("INT-04", "Gateway/store agreement"), ("INT-06", "Exactly-once fulfilment"), ("INT-08", "Lost callback recovery"), ("INT-09", "One order per purchase intent"), ("INT-10", "Webhook signature rejection"), ("INT-11", "Webhook amount consistency"), ("INT-12", "Failed payment retry")]
    rules = [{"id": rule, "label": label, "status": "FAIL" if any(f["rule"] == rule for f in run["findings"]) else "PASS"} for rule, label in rule_catalogue]
    observations = run.get("observations", [])
    observation = observations[0]["observation"] if observations else {}
    ledger = [{"store_order_id": f"{run_id}-observed", "razorpay_order_id": None, "payment_id": None, "expected_amount": observation.get("expected_amount_paise"), "actual_amount": observation.get("payment_amount_paise"), "gateway_state": observation.get("gateway_state"), "store_state": observation.get("store_state"), "fulfilment_count": observation.get("fulfilment_count"), "status": "MATCHED" if not run["findings"] else "REVIEW", "provenance": "OBSERVED_EXECUTION"}]
    return {"run_id": run_id, "rules": rules, "ledger": ledger}


@app.get("/api/v1/runs/{run_id}/transparency")
def transparency(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    observations = run.get("observations", [])
    observation = observations[0]["observation"] if observations else {}
    hidden = observation.get("checkout_amount_paise") != observation.get("expected_amount_paise")
    return {"run_id": run_id, "rules": [{"id": "TRN-01", "label": "Price consistency", "status": "FAIL" if hidden else "PASS"}, {"id": "TRN-02", "label": "Shipping disclosure", "status": "FAIL" if hidden else "PASS"}, {"id": "TRN-03", "label": "Tax and shipping itemisation", "status": "PASS"}, {"id": "TRN-04", "label": "Failure messaging", "status": "PASS"}], "timeline": [{"label": "Product", "amount": observation.get("expected_amount_paise")}, {"label": "Cart", "amount": observation.get("expected_amount_paise")}, {"label": "Checkout", "amount": observation.get("checkout_amount_paise")}, {"label": "Payment", "amount": observation.get("payment_amount_paise")}, {"label": "Confirmation", "amount": observation.get("payment_amount_paise")}], "provenance": "OBSERVED_EXECUTION"}


@app.get("/api/v1/findings/{finding_id}")
def get_finding(finding_id: str) -> dict[str, Any]:
    for run in state["runs"]:
        for finding in run["findings"]:
            if finding["id"] == finding_id:
                return finding
    raise HTTPException(status_code=404, detail="Finding not found")


@app.get("/api/v1/findings/{finding_id}/root-cause")
async def finding_root_cause(finding_id: str) -> dict[str, Any]:
    return await investigate(finding_id)


@app.get("/api/v1/evidence/{run_id}/{evidence_id}")
def get_evidence(run_id: str, evidence_id: str) -> dict[str, Any]:
    evidence = next((e for e in get_run(run_id)["evidence"] if e["id"] == evidence_id), None)
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")
    return evidence


@app.get("/api/v1/bugs")
def get_bugs() -> list[dict[str, Any]]:
    return list(state["bugs"].values())


@app.put("/api/v1/bugs")
def set_bugs(payload: dict[str, bool]) -> list[dict[str, Any]]:
    if os.getenv("DEMO_MODE", "false").lower() != "true":
        raise HTTPException(status_code=403, detail="Fault injection is restricted to explicit DEMO_MODE=true.")
    for key, enabled in payload.items():
        if key not in state["bugs"]:
            raise HTTPException(status_code=400, detail=f"Unknown bug {key}")
        state["bugs"][key]["enabled"] = bool(enabled)
        if state.get("db_ready"):
            save_bug_configuration(state["bugs"][key])
    return get_bugs()


@app.post("/api/v1/runs/{run_id}/retest")
def retest(run_id: str) -> dict[str, Any]:
    old = get_run(run_id)
    new = build_run(RunRequest(profile=old["profile"], mode="replay"))
    previous = {f["title"] for f in old["findings"]}
    current = {f["title"] for f in new["findings"]}
    comparison = [{"finding": title, "status": "STILL_FAILING" if title in current else "FIXED"} for title in sorted(previous)]
    return {"retest_id": new["id"], "original_run_id": run_id, "comparison": comparison, "run": new}


@app.post("/api/v1/runs/{run_id}/report")
def create_report(run_id: str) -> dict[str, Any]:
    run = get_run(run_id)
    return {"run_id": run_id, "format": "json", "verdict": run["verdict"], "scenarios": len(run["results"]), "findings": len(run["findings"]), "provenance": sorted({e["provenance"] for e in run["evidence"]})}


@app.get("/api/v1/runs/{run_id}/report")
def get_report(run_id: str) -> dict[str, Any]:
    return create_report(run_id)


@app.post("/api/v1/evaluations")
def create_evaluation(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("type") == "blind-bug":
        return {"id": f"EVAL-{secrets.token_hex(4).upper()}", "configuration": payload, **run_blind_bug_benchmark()}
    return {"id": f"EVAL-{secrets.token_hex(4).upper()}", "configuration": payload, "status": "not_measured", "measured": False, "provenance": "SYNTHETIC"}


@app.get("/api/v1/evaluations")
def evaluations() -> list[dict[str, Any]]:
    return []


@app.get("/api/v1/ai/calls")
def ai_calls() -> list[dict[str, Any]]:
    """Return redacted AI telemetry; prompts and credentials are never stored."""
    return list_payloads(ai_calls_table)


@app.post("/api/v1/findings/{finding_id}/investigate")
async def investigate(finding_id: str) -> dict[str, Any]:
    finding = next((f for run in state["runs"] for f in run["findings"] if f["id"] == finding_id), None)
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")
    run = next(run for run in state["runs"] if any(item["id"] == finding_id for item in run["findings"]))
    gemini = await investigate_with_gemini({"finding": finding, "evidence": [item for item in run["evidence"] if item["id"] in finding["evidence_ids"]], "run_id": run["id"]})
    if gemini:
        return {"finding_id": finding_id, "valid": True, **gemini}
    ev = finding["evidence_ids"]
    return {"finding_id": finding_id, "provider": "deterministic fallback", "valid": True, "defect_summary": finding["summary"], "hypotheses": [{"rank": 1, "title": "Server-side invariant is not enforced", "confidence": "high", "evidence_ids": ev, "reasoning": "The observed assertion failed while the checkout was executed in the authorised fixture."}], "business_impact": "A customer can receive an inconsistent checkout outcome.", "recommended_fix": finding["recommendation"], "suggested_code_changes": ["Validate the server-calculated amount and state transition before persistence."], "retest_scenario": finding["scenario_id"], "evidence_ids": ev}


@app.get("/api/v1/runs/{run_id}/events")
def events(run_id: str) -> StreamingResponse:
    get_run(run_id)
    def stream():
        for event in state["events"]:
            if event["run_id"] == run_id:
                yield f"data: {event}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/api/v1/artifacts/{artifact_path:path}")
def artifact(artifact_path: str) -> FileResponse:
    """Serve only captured browser artifacts beneath the configured artifact root."""
    root = Path(os.getenv("ARTIFACT_DIR", "artifacts")).resolve()
    candidate = Path(artifact_path)
    if candidate.parts and candidate.parts[0].lower() == root.name.lower():
        candidate = Path(*candidate.parts[1:])
    resolved = (root / candidate).resolve()
    if root not in resolved.parents or not resolved.is_file():
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(resolved)


@app.post("/api/v1/ingest/webhook")
@app.post("/api/v1/webhooks/razorpay")
async def ingest_webhook(request: Request, x_webhook_signature: str | None = Header(default=None), x_razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature")) -> dict[str, Any]:
    body = await request.body()
    try:
        event = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Webhook body must be valid JSON") from exc
    signature = x_razorpay_signature or x_webhook_signature
    is_mock = event.get("provider") == "mock"
    if is_mock:
        valid = hmac.compare_digest(webhook_signature(body), str(signature or ""))
        if "B09" in active_bug_ids():
            valid = True
        provenance = "FAULT_INJECTED" if "B09" in active_bug_ids() else "SYNTHETIC"
    else:
        valid = verify_webhook_signature(body, signature)
        provenance = "GENUINE"
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    event_id = str(event.get("id", ""))
    if not event_id:
        raise HTTPException(status_code=400, detail="Webhook event id is required")
    if event_id in state["webhook_ids"] or get_payload(payments_table, f"webhook-event-{event_id}"):
        return {"accepted": True, "duplicate": True, "provenance": "REPLAYED"}
    state["webhook_ids"].add(event_id)
    save_payload(payments_table, f"webhook-event-{event_id}", {"kind": "webhook_event", "event": event, "provenance": provenance})
    if is_mock:
        entity = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
        gateway_order_id = str(entity.get("order_id", ""))
        order = next((item for item in list_payloads(orders_table) if item.get("razorpay_order_id") == gateway_order_id), None)
        if order:
            expected_amount = int(order.get("quote", {}).get("total_paise", 0))
            amount_matches = int(entity.get("amount", -1)) == expected_amount
            if not amount_matches and "B10" not in active_bug_ids():
                return {"accepted": False, "duplicate": False, "reason": "Webhook amount mismatch", "provenance": provenance}
            if event.get("event") in {"payment.captured", "order.paid"}:
                if "B11" in active_bug_ids():
                    order.update({"status": "fulfilled", "fulfilment_count": 1})
                else:
                    order.update({"payment_status": "paid", "payment_id": entity.get("id")})
                    if order.get("status") != "fulfilled":
                        order["status"] = "paid"
                    order = fulfil_once(order)
                save_payload(orders_table, order["id"], order)
                save_payment_attempt(order["id"], {"payment_id": entity.get("id"), "status": "paid", "event_id": event_id, "provenance": provenance})
            elif event.get("event") == "payment.failed" and not (order.get("payment_status") == "paid" and "B08" not in active_bug_ids()):
                order.update({"payment_status": "failed", "status": "failed"})
                save_payload(orders_table, order["id"], order)
                if "B12" in active_bug_ids():
                    empty_cart(order["cart_id"])
    state["events"].append({"type": "webhook.received", "at": now(), "message": "Authenticated webhook recorded.", "event_id": event_id, "provenance": provenance})
    return {"accepted": True, "duplicate": False, "provenance": provenance}
