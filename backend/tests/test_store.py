from app.database import get_payload, orders_table
from app.store import create_order, get_cart, quote, update_item


def test_cart_and_order_are_persisted():
    cart_id = "pytest-cart"
    cart = update_item(cart_id, "01", 2)
    assert cart["items"]["01"] == 2
    assert get_cart(cart_id)["items"]["01"] == 2
    order = create_order(cart_id, {"name": "Synthetic Tester", "email": "test@example.test", "address": "Test Lane"})
    assert order["quote"]["total_paise"] == quote(get_cart(cart_id))["total_paise"]
    assert get_payload(orders_table, order["id"])["id"] == order["id"]
