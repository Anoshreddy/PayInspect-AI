import hashlib
import hmac

from app.mock_gateway import payment_signature, webhook_signature


def test_mock_payment_signature_is_razorpay_shaped_hmac(monkeypatch):
    monkeypatch.setenv("MOCK_GATEWAY_SECRET", "test-secret")
    expected = hmac.new(b"test-secret", b"order_mock_1|pay_mock_1", hashlib.sha256).hexdigest()
    assert payment_signature("order_mock_1", "pay_mock_1") == expected


def test_mock_webhook_signature_uses_raw_body(monkeypatch):
    monkeypatch.setenv("MOCK_GATEWAY_SECRET", "test-secret")
    body = b'{"id":"evt_mock_1"}'
    expected = hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert webhook_signature(body) == expected
