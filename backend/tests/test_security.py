import hashlib
import hmac
import json

from app.investigator import Hypothesis, Investigation, evidence_grounded
from app.payments import verify_webhook_signature


def test_webhook_signature_uses_raw_body(monkeypatch):
    secret = "webhook-test-secret"
    body = json.dumps({"id": "evt_1", "payload": {"amount": 100}}).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", secret)
    assert verify_webhook_signature(body, signature)
    assert not verify_webhook_signature(body + b" ", signature)


def test_investigation_rejects_foreign_evidence():
    result = Investigation(defect_summary="x", hypotheses=[Hypothesis(rank=1, title="x", confidence="high", evidence_ids=["EV-foreign"], reasoning="x")], business_impact="x", recommended_fix="x", suggested_code_changes=["x"], retest_scenario="PAY-001")
    assert not evidence_grounded(result, {"EV-valid"})

def test_investigation_rejects_uncited_hypothesis():
    result = Investigation(defect_summary="x", hypotheses=[Hypothesis(rank=1, title="x", confidence="high", evidence_ids=[], reasoning="x")], business_impact="x", recommended_fix="x", suggested_code_changes=["x"], retest_scenario="PAY-001")
    assert not evidence_grounded(result, {"EV-valid"})
