from decimal import Decimal
from types import SimpleNamespace

from tokentrack.services import estimate_event_cost


def test_cost_uses_cached_price_for_cached_input_and_decimal_math():
    event = SimpleNamespace(input_tokens=1_000_000, output_tokens=500_000, cached_tokens=400_000)
    rate = SimpleNamespace(input_price_per_million=Decimal("2.0"), output_price_per_million=Decimal("8.0"), cached_input_price_per_million=Decimal("0.5"), currency="USD")
    estimate = estimate_event_cost(event, rate)
    assert estimate == {"status": "estimated", "amount": Decimal("5.400000"), "currency": "USD"}


def test_unknown_price_is_explicitly_unavailable():
    event = SimpleNamespace(input_tokens=5, output_tokens=3, cached_tokens=None)
    assert estimate_event_cost(event, None) == {"status": "unpriced", "amount": None, "currency": None}


def test_unknown_token_counts_are_not_priced_as_zero():
    event = SimpleNamespace(input_tokens=None, output_tokens=3, cached_tokens=None)
    rate = SimpleNamespace(input_price_per_million=Decimal("1"), output_price_per_million=Decimal("1"), cached_input_price_per_million=None, currency="USD")
    assert estimate_event_cost(event, rate)["status"] == "unpriced"
