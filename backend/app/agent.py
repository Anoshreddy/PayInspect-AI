from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from .database import ai_calls_table, save_payload
from .investigator import selected_model


class AgentAction(BaseModel):
    action: str
    target: str = ""
    value: str = ""
    reason: str


AGENT_SCHEMA = {
    "type": "object",
    "properties": {"action": {"type": "string", "enum": ["click", "type", "wait", "finish", "give_up"]}, "target": {"type": "string"}, "value": {"type": "string"}, "reason": {"type": "string"}},
    "required": ["action", "target", "value", "reason"],
}


async def _click_button(page: Any, target: str) -> None:
    locator = page.get_by_role("button", name=target, exact=True)
    # Product cards intentionally share the same accessible "Add to bag"
    # name. The learned semantic target resolves to the first visible card,
    # matching the authorised deterministic flow.
    if await locator.count() > 1:
        locator = locator.first
    await locator.click(timeout=5000)


def _record(call_id: str, payload: dict[str, Any]) -> None:
    try:
        save_payload(ai_calls_table, call_id, payload)
    except Exception:
        pass


async def decide(observation: dict[str, Any], *, step: int, repair: bool = False) -> tuple[AgentAction | None, dict[str, Any]]:
    key = os.getenv("GEMINI_API_KEY")
    model = selected_model()
    started = time.perf_counter()
    telemetry: dict[str, Any] = {"provider": "gemini", "model": model, "operation": "agent_decide", "step": step, "repair": repair, "api_call": False}
    if not key:
        telemetry["status"] = "unconfigured"
        return None, telemetry
    prompt = {"task": "Choose exactly one safe next browser action for the authorised ChaiCart checkout.", "allowed_actions": ["click", "type", "wait", "finish", "give_up"], "rules": ["Use only targets listed in candidates.", "Never navigate, execute code, submit a payment or enter secrets.", "Use type only for the labelled synthetic customer fields.", "Finish only after the checkout form is complete."], "observation": observation, "repair": repair, "schema": AGENT_SCHEMA}
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(endpoint, headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json={"systemInstruction": {"parts": [{"text": "You are a constrained Playwright checkout agent. Return only valid JSON."}]}, "contents": [{"role": "user", "parts": [{"text": json.dumps(prompt, separators=(",", ":"))}]}], "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": AGENT_SCHEMA, "temperature": 0.0, "maxOutputTokens": 300}})
        body = response.json() if response.content else {}
        usage = body.get("usageMetadata") or {}
        telemetry.update({"status_code": response.status_code, "latency_ms": round((time.perf_counter() - started) * 1000), "usage": {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount", "thoughtsTokenCount") if key in usage}, "response_id": body.get("responseId"), "model_version": body.get("modelVersion"), "api_call": True})
        if response.status_code >= 400:
            telemetry["status"] = "http_error"
            return None, telemetry
        raw = body["candidates"][0]["content"]["parts"][0]["text"]
        action = AgentAction.model_validate(json.loads(raw))
        if action.action not in {"click", "type", "wait", "finish", "give_up"} or (action.action in {"click", "type"} and action.target not in observation.get("candidates", [])):
            telemetry["status"] = "rejected_unsafe"
            return None, telemetry
        telemetry["status"] = "accepted"
        return action, telemetry
    except (httpx.HTTPError, KeyError, TypeError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        telemetry.update({"status": "invalid_response", "latency_ms": round((time.perf_counter() - started) * 1000), "api_call": True, "error_type": type(exc).__name__})
        return None, telemetry


async def run_ai_checkout_agent(page: Any, *, max_steps: int = 30) -> dict[str, Any]:
    """Bounded observe-decide-act loop; only semantic Playwright locators execute."""
    actions: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    flow: list[dict[str, Any]] = []
    phase = "landing"
    for step in range(max_steps):
        buttons = [text.strip() for text in await page.get_by_role("button").all_inner_texts() if text.strip()]
        links = [text.strip() for text in await page.get_by_role("link").all_inner_texts() if text.strip()]
        inputs = []
        field_values: dict[str, str] = {}
        for locator in await page.locator("input").all():
            label = await locator.get_attribute("aria-label") or await locator.get_attribute("name") or await locator.get_attribute("placeholder")
            if label:
                inputs.append(label)
                field_values[label] = await locator.input_value()
        semantic_fields = ("First name", "Email", "Delivery address")
        for index, locator in enumerate(await page.get_by_role("textbox").all()):
            if index < len(semantic_fields):
                inputs.append(semantic_fields[index])
                field_values[semantic_fields[index]] = await locator.input_value()
        visible_fields = [label for label in semantic_fields if label in (await page.locator("body").inner_text())]
        inputs.extend(visible_fields)
        candidates = list(dict.fromkeys(buttons + links + inputs))
        visible_text = await page.locator("body").inner_text()
        expected_action = "wait"
        if phase == "landing" and "Explore the collection" in candidates:
            expected_action = "click:Explore the collection"
        elif phase == "collection" and "Add to bag" in candidates:
            expected_action = "click:Add to bag"
        elif phase == "collection_added":
            bag_target = next((candidate for candidate in candidates if candidate.endswith("in bag")), None)
            expected_action = f"click:{bag_target}" if bag_target else "wait"
        elif phase == "bag" and "Continue to checkout" in candidates:
            expected_action = "click:Continue to checkout"
        elif phase == "checkout" and "Almost there" in visible_text:
            missing = next((label for label in semantic_fields if not field_values.get(label)), None)
            expected_action = f"type:{missing}" if missing else "finish"
        observation = {"step": step, "url": page.url, "visible_text": visible_text[:3500], "candidates": candidates, "field_values": field_values, "expected_action": expected_action}
        action, telemetry = await decide(observation, step=step)
        calls.append(telemetry)
        _record(f"AI-AGENT-{int(time.time() * 1000)}-{step}", telemetry)
        if not action and telemetry.get("status") == "http_error":
            # Gemini 503s are transient service failures, not checkout
            # assertions. Retry the same observation once within the bounded
            # agent budget before falling back to deterministic exploration.
            await page.wait_for_timeout(1000)
            action, retry_telemetry = await decide(observation, step=step)
            calls.append(retry_telemetry)
            _record(f"AI-AGENT-RETRY-{int(time.time() * 1000)}-{step}", retry_telemetry)
        if not action:
            return {"status": "UNAVAILABLE", "actions": actions, "flow_profile": flow, "ai_calls": calls}
        if expected_action != "wait" and f"{action.action}:{action.target}" != expected_action and not (expected_action == "finish" and action.action == "finish"):
            repair_action, repair_telemetry = await decide({**observation, "error": f"The proposed action did not satisfy the deterministic checkout progress guard: expected {expected_action}."}, step=step, repair=True)
            calls.append(repair_telemetry)
            _record(f"AI-AGENT-GUARD-REPAIR-{int(time.time() * 1000)}-{step}", repair_telemetry)
            if not repair_action:
                return {"status": "REPAIR_FAILED", "actions": actions, "flow_profile": flow, "ai_calls": calls}
            action = repair_action
        action_data = action.model_dump()
        actions.append(action_data)
        try:
            if action.action == "click":
                await _click_button(page, action.target)
            elif action.action == "type":
                await page.get_by_role("textbox", name=action.target, exact=True).fill(action.value)
            elif action.action == "wait":
                await page.wait_for_timeout(min(max(int(action.value or "500"), 100), 3000))
            elif action.action == "finish":
                flow.append(action_data)
                return {"status": "PASS", "actions": actions, "flow_profile": {"version": 2, "steps": flow}, "ai_calls": calls}
            elif action.action == "give_up":
                return {"status": "GAVE_UP", "actions": actions, "flow_profile": flow, "ai_calls": calls}
            flow.append(action_data)
            if action.action == "click" and action.target == "Explore the collection":
                phase = "collection"
            elif action.action == "click" and action.target == "Add to bag":
                phase = "collection_added"
                try:
                    await page.get_by_role("button", name=re.compile(r"^\d+ in bag$")).wait_for(timeout=5000)
                except Exception:
                    pass
            elif action.action == "click" and action.target.endswith("in bag"):
                phase = "bag"
            elif action.action == "click" and action.target == "Continue to checkout":
                phase = "checkout"
        except Exception as exc:
            repair_action, repair_telemetry = await decide({**observation, "error": str(exc), "failed_target": action.target}, step=step, repair=True)
            calls.append(repair_telemetry)
            _record(f"AI-AGENT-REPAIR-{int(time.time() * 1000)}-{step}", repair_telemetry)
            if not repair_action:
                return {"status": "REPAIR_FAILED", "actions": actions, "flow_profile": flow, "ai_calls": calls}
            try:
                if repair_action.action == "click":
                    await _click_button(page, repair_action.target)
                elif repair_action.action == "type":
                    await page.get_by_role("textbox", name=repair_action.target, exact=True).fill(repair_action.value)
                else:
                    return {"status": "REPAIR_UNSUPPORTED", "actions": actions, "flow_profile": flow, "ai_calls": calls}
                flow.append({**repair_action.model_dump(), "repaired": True})
                if repair_action.action == "click" and repair_action.target == "Explore the collection":
                    phase = "collection"
                elif repair_action.action == "click" and repair_action.target == "Add to bag":
                    phase = "collection_added"
                    try:
                        await page.get_by_role("button", name=re.compile(r"^\d+ in bag$")).wait_for(timeout=5000)
                    except Exception:
                        pass
                elif repair_action.action == "click" and repair_action.target.endswith("in bag"):
                    phase = "bag"
                elif repair_action.action == "click" and repair_action.target == "Continue to checkout":
                    phase = "checkout"
            except Exception:
                return {"status": "REPAIR_FAILED", "actions": actions, "flow_profile": flow, "ai_calls": calls}
    return {"status": "STEP_LIMIT", "actions": actions, "flow_profile": flow, "ai_calls": calls}


async def replay_learned_flow(page: Any, flow_profile: dict[str, Any]) -> dict[str, Any]:
    """Replay a previously accepted semantic flow without another LLM call."""
    executed = []
    for step in flow_profile.get("steps", []):
        action = AgentAction.model_validate(step)
        if action.action == "click":
            await _click_button(page, action.target)
        elif action.action == "type":
            await page.get_by_role("textbox", name=action.target, exact=True).fill(action.value)
        elif action.action == "wait":
            await page.wait_for_timeout(min(max(int(action.value or "500"), 100), 3000))
        executed.append(action.model_dump())
    return {"status": "PASS", "steps": executed, "ai_calls": 0, "provenance": "REPLAYED"}
