import pytest

from tests.offline.shared.pii_masking import mask_pii


@pytest.mark.parametrize("value", [
    "client@example.invalid", "guest+order@example.invalid", "@demo_client",
    "https://example.invalid/order?id=fixture", "www.example.invalid/account/guest",
    "+1 (202) 555-0100", "+7 (000) 000-00-00", "0000 0000 0000 0000",
    "00 00 000000", "000-000-000 00", "00000000000000000000",
])
def test_contact_or_identifier_is_removed(value):
    masked = mask_pii("Order: " + value + "!")
    assert masked.startswith("Order: [") and masked.endswith("]!")
    assert mask_pii(masked) == masked


def test_order_details_survive():
    text = "2 pizzas, 30 cm each, by 18:30."
    assert mask_pii(text) == text
    assert mask_pii("") == ""
