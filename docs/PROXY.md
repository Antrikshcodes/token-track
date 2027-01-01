# OpenAI-Compatible Local Proxy

TokenTrack exposes an optional OpenAI-compatible proxy at `/v1/chat/completions` and `/v1/models` so supported clients can opt in to local usage capture.

## Configuration

Point your client to `http://127.0.0.1:8000/v1`:

```sh
export OPENAI_BASE_URL=http://127.0.0.1:8000/v1
```

Optional attribution headers:
- `X-TokenTrack-Agent`: Associate requests with an agent name
- `X-TokenTrack-Project`: Associate requests with a project name or numeric ID
- `X-TokenTrack-Session-Id`: Link requests to an active session

## Security Controls

- Upstream URL (`TOKENTRACK_PROXY_UPSTREAM_URL`, default `https://api.openai.com/v1`) must use `http`/`https` and a hostname listed in `TOKENTRACK_PROXY_ALLOWED_HOSTS` (default `api.openai.com,127.0.0.1,localhost`) to prevent SSRF abuse.
- Request payloads are capped at `TOKENTRACK_PROXY_MAX_BODY_BYTES` (2 MB default) with `TOKENTRACK_PROXY_TIMEOUT_SECONDS` (120s default).
- `Authorization` headers are forwarded only to the validated upstream and are never logged or stored.
