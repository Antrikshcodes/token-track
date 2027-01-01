from collections import defaultdict
from datetime import date
from typing import Iterable

from tokentrack.models import UsageEvent


def _event_total(event: UsageEvent) -> int | None:
    if event.total_tokens is not None:
        return event.total_tokens
    if event.input_tokens is None or event.output_tokens is None:
        return None
    return event.input_tokens + event.output_tokens


def total_input_tokens(events: Iterable[UsageEvent]) -> int:
    return sum(event.input_tokens or 0 for event in events)


def total_output_tokens(events: Iterable[UsageEvent]) -> int:
    return sum(event.output_tokens or 0 for event in events)


def total_tokens(events: Iterable[UsageEvent]) -> int:
    return sum(value for event in events if (value := _event_total(event)) is not None)


def total_cached_tokens(events: Iterable[UsageEvent]) -> int:
    return sum(event.cached_tokens or 0 for event in events)


def total_reasoning_tokens(events: Iterable[UsageEvent]) -> int:
    return sum(event.reasoning_tokens or 0 for event in events)


def average_tokens_per_request(events: Iterable[UsageEvent]) -> float:
    rows = list(events)
    known = [value for event in rows if (value := _event_total(event)) is not None]
    return sum(known) / len(known) if known else 0.0


def tokens_by(events: Iterable[UsageEvent], attribute: str) -> dict[str, int]:
    result: dict[str, int] = defaultdict(int)
    for event in events:
        value = getattr(event, attribute)
        key = str(value) if value is not None else "unassigned"
        value = _event_total(event)
        if value is not None:
            result[key] += value
    return dict(result)


def daily_token_totals(events: Iterable[UsageEvent]) -> dict[date, int]:
    result: dict[date, int] = defaultdict(int)
    for event in events:
        day = event.started_at.date()
        value = _event_total(event)
        if value is not None:
            result[day] += value
    return dict(sorted(result.items()))
