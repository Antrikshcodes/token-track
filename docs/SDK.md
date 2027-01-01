# TokenTrack Python SDK

The official `tokentrack-sdk` package lets Python scripts, agents, and services report verified AI usage events to a local TokenTrack server.

## Installation

```sh
pip install -e ./sdk
```

## Quickstart

```python
from tokentrack_sdk import TokenTrack

tracker = TokenTrack(base_url="http://127.0.0.1:8000")

tracker.record_usage(
    provider="openai",
    model="gpt-4.1",
    input_tokens=1200,
    output_tokens=450,
    agent="coding-agent",
    project="my-project",
)
```

## Batch Submission & Retries

- `tracker.record_batch([...])` submits up to 500 `UsageRecord` items in one `POST /api/usage/events/batch` call.
- Transient `429`/`5xx`/timeout errors are retried with bounded backoff (`max_retries=2` by default).
- Every event carries a deterministic or generated `event_id` for idempotency.
