from datetime import datetime, timezone
from types import SimpleNamespace

from tokentrack.token_math import average_tokens_per_request, daily_token_totals, total_cached_tokens, total_input_tokens, total_output_tokens, total_reasoning_tokens, total_tokens


def event(input_tokens, output_tokens, total=None, cached=None, reasoning=None, day=1):
    return SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=total, cached_tokens=cached, reasoning_tokens=reasoning, started_at=datetime(2026, 5, day, tzinfo=timezone.utc))


def test_token_totals_keep_cached_and_reasoning_as_subsets():
    rows = [event(100, 40, cached=30, reasoning=10), event(20, 10, total=35, cached=5, reasoning=2)]
    assert total_input_tokens(rows) == 120
    assert total_output_tokens(rows) == 50
    assert total_cached_tokens(rows) == 35
    assert total_reasoning_tokens(rows) == 12
    assert total_tokens(rows) == 175


def test_average_tokens_per_request_includes_zero_and_empty_cases():
    assert average_tokens_per_request([event(10, 5), event(0, 0)]) == 7.5
    assert average_tokens_per_request([]) == 0


def test_daily_totals_group_by_event_start_date():
    result = daily_token_totals([event(2, 3, day=1), event(4, 1, day=1), event(8, 2, day=2)])
    assert {day.isoformat(): tokens for day, tokens in result.items()} == {"2026-05-01": 10, "2026-05-02": 10}


def test_unknown_input_or_output_does_not_become_a_zero_token_request():
    rows = [event(7, None), event(None, None)]
    assert total_tokens(rows) == 0
    assert average_tokens_per_request(rows) == 0
    assert daily_token_totals(rows) == {}
