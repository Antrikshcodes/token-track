import pytest
from pydantic import ValidationError

from tokentrack.schemas import UsageEventCreate


def valid_payload(**changes):
    values = {"provider": "Ollama", "model": "llama3", "input_tokens": 10, "output_tokens": 5, "started_at": "2026-05-01T10:00:00Z", "tracking_source": "ollama_api", "accuracy_status": "verified"}
    values.update(changes)
    return values


def test_event_derives_total_without_adding_subsets():
    event = UsageEventCreate.model_validate(valid_payload(cached_tokens=4, reasoning_tokens=3))
    assert event.total_tokens == 15


@pytest.mark.parametrize("field", ["input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens", "total_tokens", "inference_duration_ms"])
def test_negative_counts_and_durations_are_rejected(field):
    with pytest.raises(ValidationError):
        UsageEventCreate.model_validate(valid_payload(**{field: -1}))


def test_verified_event_does_not_treat_missing_tokens_as_zero():
    with pytest.raises(ValidationError, match="require both input_tokens and output_tokens"):
        UsageEventCreate.model_validate(valid_payload(input_tokens=None))


def test_timestamps_must_have_timezones_and_valid_order():
    with pytest.raises(ValidationError, match="timezone"):
        UsageEventCreate.model_validate(valid_payload(started_at="2026-05-01T10:00:00"))
    with pytest.raises(ValidationError, match="at or after"):
        UsageEventCreate.model_validate(valid_payload(completed_at="2026-05-01T09:00:00Z"))


def test_optional_metadata_and_unavailable_counts_are_supported():
    event = UsageEventCreate.model_validate(valid_payload(input_tokens=None, output_tokens=None, accuracy_status="unavailable", metadata={}))
    assert event.total_tokens is None
    assert event.metadata == {}
