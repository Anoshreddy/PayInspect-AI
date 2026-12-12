from __future__ import annotations

import json
import os
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from .database import ai_calls_table, save_payload


class Hypothesis(BaseModel):
    rank: int = Field(ge=1)
    title: str
    confidence: str
    evidence_ids: list[str] = Field(default_factory=list)
    reasoning: str


class Investigation(BaseModel):
    defect_summary: str
    hypotheses: list[Hypothesis]
    business_impact: str
    recommended_fix: str
    suggested_code_changes: list[str]
    retest_scenario: str
    evidence_ids: list[str] = Field(default_factory=list)


def evidence_grounded(result: Investigation, valid_ids: set[str]) -> bool:
    if not result.evidence_ids or not set(result.evidence_ids).issubset(valid_ids):
        return False
    if not result.hypotheses or any(not item.evidence_ids for item in result.hypotheses):
        return False
    cited = {evidence_id for item in result.hypotheses for evidence_id in item.evidence_ids}
    return bool(cited) and cited.issubset(valid_ids)


def selected_model() -> str:
    return os.getenv("LLM_MODEL", "gemini-flash-lite-latest")


def investigation_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "defect_summary": {"type": "string"},
            "hypotheses": {"type": "array", "items": {"type": "object", "properties": {"rank": {"type": "integer"}, "title": {"type": "string"}, "confidence": {"type": "string"}, "evidence_ids": {"type": "array", "items": {"type": "string"}}, "reasoning": {"type": "string"}}, "required": ["rank", "title", "confidence", "evidence_ids", "reasoning"]}},
            "business_impact": {"type": "string"},
            "recommended_fix": {"type": "string"},
            "suggested_code_changes": {"type": "array", "items": {"type": "string"}},
            "retest_scenario": {"type": "string"},
            "evidence_ids": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["defect_summary", "hypotheses", "business_impact", "recommended_fix", "suggested_code_changes", "retest_scenario", "evidence_ids"],
    }


def _record_ai_call(call_id: str, payload: dict[str, Any]) -> None:
    try:
        save_payload(ai_calls_table, call_id, payload)
    except Exception:
        pass


async def _generate(bundle: dict[str, Any], *, attempt: int) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    api_key = os.getenv("GEMINI_API_KEY")
    model = selected_model()
    started = time.perf_counter()
    telemetry: dict[str, Any] = {"provider": "gemini", "model": model, "operation": "generateContent", "attempt": attempt, "status": "not_started"}
    if not api_key:
        telemetry.update({"status": "unconfigured", "latency_ms": 0, "api_call": False})
        return None, telemetry
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    evidence_ids = {item["id"] for item in bundle.get("evidence", [])}
    instruction = {
        "task": "Explain the deterministic payment reliability finding using only the supplied evidence.",
        "rules": ["Every factual claim must be supported by top-level evidence_ids.", "Every hypothesis must cite supplied evidence IDs.", "Do not invent gateway behaviour, money loss, source locations or facts.", "Use suggestions when source code is unavailable.", "Return only the JSON object matching the schema."],
        "response_schema": investigation_schema(),
        "bundle": bundle,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(endpoint, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"}, json={"systemInstruction": {"parts": [{"text": "You are an evidence-grounded payment reliability investigator."}]}, "contents": [{"role": "user", "parts": [{"text": json.dumps(instruction, separators=(",", ":"))}]}], "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": investigation_schema(), "temperature": 0.1, "maxOutputTokens": 1400}})
        elapsed = round((time.perf_counter() - started) * 1000)
        body = response.json() if response.content else {}
        usage = body.get("usageMetadata") or {}
        telemetry.update({"status_code": response.status_code, "latency_ms": elapsed, "usage": {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount", "thoughtsTokenCount") if key in usage}, "response_id": body.get("responseId"), "model_version": body.get("modelVersion"), "api_call": True})
        if response.status_code >= 400:
            telemetry["status"] = "http_error"
            return None, telemetry
        raw = body["candidates"][0]["content"]["parts"][0]["text"]
        result = Investigation.model_validate(json.loads(raw))
        if not evidence_grounded(result, evidence_ids):
            telemetry["status"] = "rejected_ungrounded"
            return None, telemetry
        telemetry["status"] = "accepted"
        return {"provider": "gemini", **result.model_dump(), "ai_telemetry": telemetry}, telemetry
    except (httpx.HTTPError, KeyError, TypeError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        telemetry.update({"status": "invalid_response", "latency_ms": round((time.perf_counter() - started) * 1000), "api_call": True, "error_type": type(exc).__name__})
        return None, telemetry


async def investigate_with_gemini(bundle: dict[str, Any]) -> dict[str, Any] | None:
    call_base = f"AI-{int(time.time() * 1000)}"
    if not os.getenv("GEMINI_API_KEY"):
        _record_ai_call(call_base, {"operation": "generateContent", "provider": "gemini", "model": selected_model(), "status": "unconfigured", "api_call": False})
        return None
    for attempt in (1, 2):
        result, telemetry = await _generate(bundle, attempt=attempt)
        _record_ai_call(f"{call_base}-{attempt}", {"operation": "generateContent", "provider": "gemini", "model": selected_model(), **telemetry, "run_id": bundle.get("run_id")})
        if result:
            return result
        if telemetry.get("status") not in {"invalid_response", "rejected_ungrounded"}:
            break
    return None
