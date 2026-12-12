from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from typing import Any

import httpx

from .database import get_payload, payments_table, save_payload


MOCK_PROVENANCE = "SYNTHETIC"


def gateway_base_url() -> str:
    return os.getenv("MOCK_GATEWAY_URL", "http://127.0.0.1:8000/api/v1/mock-gateway").rstrip("/")


def gateway_secret() -> str:
    return os.getenv("MOCK_GATEWAY_SECRET", "payinspect-local-mock-secret")


def payment_signature(order_id: str, payment_id: str) -> str:
    return hmac.new(gateway_secret().encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


def webhook_signature(raw_body: bytes) -> str:
    return hmac.new(gateway_secret().encode(), raw_body, hashlib.sha256).hexdigest()


async def create_order_http(amount_paise: int, receipt: str, notes: dict[str, str] | None = None) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(f"{gateway_base_url()}/v1/orders", json={"amount": amount_paise, "currency": "INR", "receipt": receipt, "notes": notes or {}})
        response.raise_for_status()
        return response.json()


async def create_payment_http(order_id: str, *, method: str = "upi", outcome: str = "success", delay_ms: int = 0, duplicate_events: int = 1, out_of_order: bool = False, lose_callback: bool = False, amount_paise: int | None = None, invalid_signature: bool = False) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(f"{gateway_base_url()}/v1/orders/{order_id}/payments", json={"method": method, "outcome": outcome, "delay_ms": delay_ms, "duplicate_events": duplicate_events, "out_of_order": out_of_order, "lose_callback": lose_callback, "amount": amount_paise, "invalid_signature": invalid_signature})
        response.raise_for_status()
        return response.json()


def create_order_record(amount_paise: int, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
    order_id = f"order_mock_{secrets.token_hex(8)}"
    order = {"id": order_id, "entity": "order", "amount": amount_paise, "amount_paid": 0, "amount_due": amount_paise, "currency": "INR", "receipt": receipt, "status": "created", "attempts": 0, "notes": notes, "created_at": int(time.time()), "provenance": MOCK_PROVENANCE}
    save_payload(payments_table, f"mock-order-{order_id}", {"kind": "mock_order", **order})
    return order


def get_order_record(order_id: str) -> dict[str, Any] | None:
    return get_payload(payments_table, f"mock-order-{order_id}")


def save_payment_record(payment: dict[str, Any]) -> None:
    save_payload(payments_table, f"mock-payment-{payment['id']}", {"kind": "mock_payment", **payment})


def payment_record(order: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    success = str(payload.get("outcome", "success")).lower() == "success"
    payment_id = f"pay_mock_{secrets.token_hex(8)}"
    amount = int(payload.get("amount") or order["amount"])
    status = "captured" if success else "failed"
    payment = {"id": payment_id, "entity": "payment", "amount": amount, "currency": order["currency"], "status": status, "order_id": order["id"], "method": payload.get("method", "upi"), "captured": success, "error_code": None if success else "PAYMENT_FAILED", "error_description": None if success else "Mock payment failure requested", "created_at": int(time.time()), "provenance": "FAULT_INJECTED" if payload.get("fault_injected") else MOCK_PROVENANCE}
    payment["razorpay_signature"] = payment_signature(order["id"], payment_id)
    if payload.get("invalid_signature"):
        payment["razorpay_signature"] = "invalid-mock-signature"
    save_payment_record(payment)
    return payment
