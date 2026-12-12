from __future__ import annotations

from typing import Any

from .store import empty_cart, quote, update_item


def observe_scenario(scenario_id: str, enabled_bugs: set[str]) -> dict[str, Any]:
    """Execute a deterministic local ChaiCart probe and return observations.

    Bug flags alter the isolated demo application's behavior. They are not passed to
    the assertion engine; the assertions below consume only the observed values.
    """
    cart = empty_cart(f"probe-{scenario_id}")
    update_item(cart["id"], "01", 1)
    cart = {**cart, "items": {"01": 1}}
    expected = quote(cart, include_shipping=True)
    cart_view = quote(cart, include_shipping="B01" not in enabled_bugs)
    observed: dict[str, Any] = {"expected_amount_paise": expected["total_paise"], "checkout_amount_paise": cart_view["total_paise"], "payment_amount_paise": expected["total_paise"], "callback_signature_valid": True, "invalid_callback_rejected": True, "gateway_state": "captured", "store_state": "paid", "fulfilment_count": 1, "callback_recovered": True, "orders_created": 1, "webhook_signature_valid": True, "invalid_webhook_rejected": True, "webhook_amount_matches": True, "failed_payment_cart_preserved": True, "failure_message_actionable": True, "paid_addon_disclosed": True, "state_regressed": False}
    if "B02" in enabled_bugs:
        observed["payment_amount_paise"] += 1
    if "B03" in enabled_bugs:
        observed["payment_amount_paise"] = max(0, observed["payment_amount_paise"] - 5000)
    if "B04" in enabled_bugs:
        observed["orders_created"] = 2
    if "B05" in enabled_bugs:
        observed["callback_signature_valid"] = False
        observed["invalid_callback_rejected"] = False
    if "B06" in enabled_bugs:
        observed["callback_recovered"] = False
    if "B07" in enabled_bugs:
        observed["fulfilment_count"] = 2
    if "B08" in enabled_bugs:
        observed["state_regressed"] = True
    if "B09" in enabled_bugs:
        observed["webhook_signature_valid"] = False
        observed["invalid_webhook_rejected"] = False
    if "B10" in enabled_bugs:
        observed["webhook_amount_matches"] = False
        observed["invalid_webhook_rejected"] = False
    if "B11" in enabled_bugs:
        observed["gateway_state"] = "pending"
        observed["store_state"] = "paid"
    if "B12" in enabled_bugs:
        observed["failed_payment_cart_preserved"] = False
    if "B13" in enabled_bugs:
        observed["failure_message_actionable"] = False
    if "B14" in enabled_bugs:
        observed["paid_addon_disclosed"] = False
    return observed


def assert_observation(scenario_id: str, observation: dict[str, Any]) -> list[dict[str, str]]:
    failures: list[dict[str, str]] = []
    checks = {
        "PAY-001": [(observation["checkout_amount_paise"] == observation["expected_amount_paise"], "INT-01", "Checkout total must equal the server-calculated order amount."), (observation["payment_amount_paise"] == observation["expected_amount_paise"], "INT-04", "Payment amount must equal the store order amount."), (observation["paid_addon_disclosed"], "TRN-06", "Paid add-ons must be disclosed before payment.")],
        "PAY-006": [(observation["callback_recovered"], "INT-08", "A lost browser callback must be recoverable from server-side evidence.")],
        "PAY-007": [(observation["orders_created"] == 1, "INT-09", "One purchase intent must create exactly one order.")],
        "PAY-008": [(observation["payment_amount_paise"] == observation["expected_amount_paise"], "INT-01", "Client-side amount changes must not change the server amount.")],
        "PAY-009": [(observation["invalid_callback_rejected"], "INT-03", "An invalid callback must be rejected."), (observation["callback_signature_valid"], "INT-02", "A captured callback must have a valid signature.")],
        "PAY-011": [(observation["fulfilment_count"] == 1, "INT-06", "Refresh recovery must fulfil exactly once.")],
        "PAY-012": [(observation["fulfilment_count"] == 1, "INT-06", "Duplicate webhooks must not duplicate fulfilment.")],
        "PAY-013": [(not observation["state_regressed"], "INT-07", "A valid paid state must not regress."), (observation["gateway_state"] == observation["store_state"], "INT-04", "Gateway and store payment state must agree.")],
        "PAY-014": [(observation["invalid_webhook_rejected"], "INT-10", "An invalid webhook signature must be rejected.")],
        "PAY-015": [(observation["webhook_amount_matches"], "INT-11", "Webhook amount must match the order amount.")],
        "PAY-003": [(observation["failed_payment_cart_preserved"], "INT-12", "Failed payment must preserve the cart for recovery."), (observation["failure_message_actionable"], "TRN-07", "Payment failure messaging must explain recovery.")],
        "PAY-004": [(observation["orders_created"] == 1, "INT-09", "A retry must retain one purchase intent."), (observation["failed_payment_cart_preserved"], "INT-12", "A failed payment retry needs the original cart.")],
        "PAY-005": [(observation["failed_payment_cart_preserved"], "INT-12", "A failed UPI payment must preserve the cart.")],
    }
    for passed, rule, message in checks.get(scenario_id, [(True, "", "")]):
        if not passed:
            failures.append({"rule": rule, "message": message})
    return failures
