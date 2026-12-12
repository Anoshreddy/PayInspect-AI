from __future__ import annotations

import os
import secrets
from typing import Any

from .database import carts_table, orders_table, payments_table, get_payload, list_payloads, save_payload


PRODUCTS = [
    {"id": "01", "name": "Nilgiri Frost", "category": "Black tea", "price_paise": 78000, "description": "A brisk high-grown tea with citrus lift.", "sku": "CC-NF-01", "stock": 24},
    {"id": "02", "name": "Monsoon Oolong", "category": "Oolong tea", "price_paise": 92000, "description": "Floral, rounded and quietly complex.", "sku": "CC-MO-02", "stock": 18},
    {"id": "03", "name": "Kumaon Breakfast", "category": "Black tea", "price_paise": 69000, "description": "Malt, honey and a clean finish.", "sku": "CC-KB-03", "stock": 30},
    {"id": "04", "name": "Saffron Masala", "category": "Chai blend", "price_paise": 56000, "description": "A warming blend of spice and saffron.", "sku": "CC-SM-04", "stock": 25},
    {"id": "05", "name": "Cedarwood Roast", "category": "Coffee", "price_paise": 88000, "description": "Dark chocolate and cedar in a slow roast.", "sku": "CC-CR-05", "stock": 21},
    {"id": "06", "name": "Estate No. 4", "category": "Coffee", "price_paise": 96000, "description": "Stone fruit acidity and toasted almond.", "sku": "CC-EN-06", "stock": 16},
    {"id": "07", "name": "Darjeeling Spring", "category": "Green tea", "price_paise": 84000, "description": "Fresh garden notes and a long finish.", "sku": "CC-DS-07", "stock": 20},
    {"id": "08", "name": "Cocoa Husk Tisane", "category": "Herbal", "price_paise": 52000, "description": "Soft cacao aroma with no caffeine.", "sku": "CC-CH-08", "stock": 19},
]


def bugs() -> set[str]:
    # The orchestration layer supplies the active set; this local hook keeps store logic independent.
    return set()


def get_product(product_id: str) -> dict[str, Any]:
    product = next((item for item in PRODUCTS if item["id"] == product_id), None)
    if not product:
        raise ValueError("Unknown product")
    return product


def empty_cart(cart_id: str) -> dict[str, Any]:
    cart = {"id": cart_id, "items": {}, "customer": None, "updated_at": None}
    save_payload(carts_table, cart_id, cart)
    return cart


def get_cart(cart_id: str) -> dict[str, Any]:
    return get_payload(carts_table, cart_id) or empty_cart(cart_id)


def update_item(cart_id: str, product_id: str, quantity: int) -> dict[str, Any]:
    product = get_product(product_id)
    if quantity < 0 or quantity > product["stock"]:
        raise ValueError("Quantity is outside available stock")
    cart = get_cart(cart_id)
    if quantity == 0:
        cart["items"].pop(product_id, None)
    else:
        cart["items"][product_id] = quantity
    save_payload(carts_table, cart_id, cart)
    return cart


def quote(cart: dict[str, Any], *, include_shipping: bool = True) -> dict[str, Any]:
    lines = []
    subtotal = 0
    for product_id, quantity in cart["items"].items():
        product = get_product(product_id)
        line_total = product["price_paise"] * quantity
        subtotal += line_total
        lines.append({"product_id": product_id, "sku": product["sku"], "name": product["name"], "quantity": quantity, "unit_price_paise": product["price_paise"], "line_total_paise": line_total})
    shipping = 0 if subtotal >= 150000 or not include_shipping else 12000
    tax = round(subtotal * 0.05)
    total = subtotal + shipping + tax
    return {"lines": lines, "subtotal_paise": subtotal, "shipping_paise": shipping, "tax_paise": tax, "total_paise": total}


def create_order(cart_id: str, customer: dict[str, str], *, intent_id: str | None = None, allow_duplicate: bool = False, observed_quote: dict[str, Any] | None = None) -> dict[str, Any]:
    cart = get_cart(cart_id)
    calculated = quote(cart)
    if intent_id and not allow_duplicate:
        existing = next((item for item in list_payloads(orders_table) if item.get("purchase_intent") == intent_id and item.get("status") in {"pending", "paid", "fulfilled"}), None)
        if existing:
            return existing
    order_id = f"CC-{secrets.token_hex(5).upper()}"
    order = {"id": order_id, "cart_id": cart_id, "purchase_intent": intent_id or cart_id, "customer": customer, "quote": calculated, "status": "pending", "payment_status": "unpaid", "razorpay_order_id": None, "payment_id": None, "fulfilment_count": 0, "provenance": "SYNTHETIC" if os.getenv("DEMO_MODE", "false").lower() == "true" else "UNCONFIGURED"}
    if observed_quote:
        order["observed_quote"] = observed_quote
    save_payload(orders_table, order_id, order)
    return order


def save_payment_attempt(order_id: str, payload: dict[str, Any]) -> None:
    save_payload(payments_table, f"{order_id}-{payload.get('payment_id', 'pending')}", {"order_id": order_id, **payload})


def fulfil_once(order: dict[str, Any]) -> dict[str, Any]:
    if order.get("payment_status") != "paid":
        return order
    if order.get("fulfilment_count", 0) == 0:
        order["fulfilment_count"] = 1
        order["status"] = "fulfilled"
    return order
