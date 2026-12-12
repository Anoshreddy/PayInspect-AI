from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

import httpx


class PaymentConfigurationError(RuntimeError):
    pass


def require_test_mode() -> tuple[str, str]:
    key_id = os.getenv("RAZORPAY_KEY_ID", "")
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "")
    if not key_id.startswith("rzp_test_"):
        raise PaymentConfigurationError("RAZORPAY_KEY_ID must begin with rzp_test_.")
    if not key_secret:
        raise PaymentConfigurationError("RAZORPAY_KEY_SECRET is required for server-side payment calls.")
    return key_id, key_secret


async def create_order(amount_paise: int, receipt: str, notes: dict[str, str] | None = None) -> dict[str, Any]:
    key_id, key_secret = require_test_mode()
    async with httpx.AsyncClient(timeout=20, auth=(key_id, key_secret)) as client:
        response = await client.post("https://api.razorpay.com/v1/orders", json={"amount": amount_paise, "currency": "INR", "receipt": receipt, "notes": notes or {}})
        response.raise_for_status()
        return response.json()


def verify_payment_signature(order_id: str, payment_id: str, signature: str) -> bool:
    _, key_secret = require_test_mode()
    expected = hmac.new(key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(raw_body: bytes, signature: str | None) -> bool:
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
