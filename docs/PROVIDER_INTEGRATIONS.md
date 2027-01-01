# Provider integrations

TokenTrack keeps usage honest: no usage values are seeded, simulated, or fabricated. Provider adapters distinguish `verified`, `estimated`, `imported`, and `unavailable` accuracy statuses and preserve source metadata.

## Ollama (Local Runtime)

Phase 3 connects TokenTrack to a locally running Ollama instance (default endpoint: `http://127.0.0.1:11434`).

### Installing and running Ollama

1. Install Ollama from [ollama.com](https://ollama.com) (or `brew install ollama` on macOS).
2. Start the local Ollama server:
   ```sh
   ollama serve
   ```
3. Pull at least one model:
   ```sh
   ollama pull qwen2.5:7b
   ```

### Connecting Ollama to TokenTrack

TokenTrack reads the following optional environment variables (prefixed with `TOKENTRACK_`):

- `TOKENTRACK_OLLAMA_HOST` (default `127.0.0.1`)
- `TOKENTRACK_OLLAMA_PORT` (default `11434`)
- `TOKENTRACK_OLLAMA_BASE_URL` (optional full URL override)
- `TOKENTRACK_OLLAMA_TIMEOUT_SECONDS` (default `5.0`)
- `TOKENTRACK_OLLAMA_GENERATE_TIMEOUT_SECONDS` (default `120.0`)
- `TOKENTRACK_OLLAMA_HEALTH_CACHE_SECONDS` (default `15.0`)
- `TOKENTRACK_OLLAMA_MONITOR_ENABLED` (default `true`)
- `TOKENTRACK_OLLAMA_MONITOR_INTERVAL_SECONDS` (default `30.0`)

In the dashboard, open **Providers** (or click the connection indicator in the top bar) to view connection status, test connectivity, and synchronize installed models.

### Model discovery and synchronization

- `GET /api/tags` is used to discover locally installed models and capture metadata (`name`, `model_identifier`, `family`, `parameter_size`, `quantization_level`, `model_format`, `size_bytes`, `digest`, `modified_at`).
- Models are upserted under the `Ollama` provider (`provider_type="local"`, `is_local=True`) without creating duplicates.
- If a model is later uninstalled from Ollama, TokenTrack marks `is_installed=False` and preserves the model row and all historical `usage_events`.

### Telemetry collection and streaming

- Requests routed through `/api/ollama/generate` or `/api/ollama/chat` (both `stream=false` and `stream=true`) are instrumented by `OllamaUsageCollector`.
- `prompt_eval_count` maps to `input_tokens`, `eval_count` maps to `output_tokens`, and `total_tokens` is computed as `input_tokens + output_tokens` only when both are present. Actual `0` values are preserved and never treated as missing.
- Ollama durations (`total_duration`, `load_duration`, `prompt_eval_duration`, `eval_duration`) are reported in nanoseconds and converted to integer milliseconds while preserving raw nanosecond values in `metadata.durations_ns`.
- Streaming responses (`application/x-ndjson`) are parsed chunk-by-chunk by `StreamingTelemetryCollector`, emitting **one** `UsageEvent` per completed or interrupted request. Interrupted or incomplete streams are marked `accuracy_status="unavailable"` with `partial_telemetry=True`—token counts are never fabricated.

### What is and is not observable

- **Observable**: Requests routed through TokenTrack's `/api/ollama/generate` or `/api/ollama/chat` endpoints, and events explicitly submitted to `POST /api/usage/events`.
- **Not automatically observable**: Ollama's `/api/tags` and REST API do not expose a global historical usage log. Requests sent directly to `127.0.0.1:11434` by unrelated external applications are not automatically captured unless those tools are routed through TokenTrack or explicitly report usage.

### Troubleshooting connection issues

- **Disconnected**: Verify `ollama serve` is running on `127.0.0.1:11434` (`curl http://127.0.0.1:11434/api/version`).
- **Timeout**: Increase `TOKENTRACK_OLLAMA_TIMEOUT_SECONDS` or `TOKENTRACK_OLLAMA_GENERATE_TIMEOUT_SECONDS` if large models take longer to load.
- **No models shown**: Run `ollama list` to confirm models are pulled, then click **Sync models** or call `POST /api/ollama/sync`.

## Cloud AI Providers (OpenAI, Anthropic, Google Gemini)

Phase 4 adds adapters for OpenAI, Anthropic, and Google Gemini under `backend/src/tokentrack/integrations/`.

### Credential configuration

Set environment variables (`TOKENTRACK_OPENAI_API_KEY`, `TOKENTRACK_ANTHROPIC_API_KEY`, `TOKENTRACK_GEMINI_API_KEY`) or configure keys in the dashboard **Providers** view (saved locally with `0600` permissions). Raw keys are never returned by any API endpoint.

### Supported telemetry

- **OpenAI**: `/v1/models`, `/v1/chat/completions` (`stream_options.include_usage=true` when streaming), `/v1/responses`. Captures `input_tokens`/`prompt_tokens`, `output_tokens`/`completion_tokens`, `total_tokens`, `cached_tokens`, and `reasoning_tokens`.
- **Anthropic**: `/v1/models`, `/v1/messages` (sync and SSE `message_start` + `message_delta`). Captures `input_tokens`, `output_tokens`, `cache_read_input_tokens` (mapped to `cached_tokens`), and `cache_creation_input_tokens` (preserved in metadata).
- **Google Gemini**: `/v1beta/models`, `:generateContent`, `:streamGenerateContent?alt=sse`. Captures `promptTokenCount`, `candidatesTokenCount`, `totalTokenCount`, `cachedContentTokenCount`, and `thoughtsTokenCount`.

### Observation boundaries

- Cloud API keys only authorize requests made through those APIs; they do **not** expose consumer subscription usage (such as ChatGPT Plus/Pro or Claude.ai web sessions) or uninstrumented external tools.
- TokenTrack records usage from requests routed through `/api/providers/{provider_id}/invoke` or explicitly ingested via `POST /api/usage/events`.
- Optional `agent`, `project_id`, and `session_id` fields on provider invoke requests and `POST /api/usage/events` link provider telemetry directly to TokenTrack's Agent, Project, Session, and Time Intelligence workflows without claiming automatic detection of unrelated external apps.
