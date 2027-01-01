# Security

- The API defaults to loopback (`127.0.0.1`) and only permits browser requests from the local dashboard origins.
- Keep real `.env` files, SQLite databases, logs, and local virtual environments out of version control; `.gitignore` covers these paths and file types.
- `.env.example` contains placeholders only.
- Cloud provider API keys (OpenAI, Anthropic, Google Gemini) can be supplied via `TOKENTRACK_*_API_KEY` environment variables or stored locally in `~/.config/tokentrack/credentials.json` (created with `0600` file permissions).
- Raw API keys are **never** returned by API endpoints, **never** logged, and **never** sent to the frontend—only masked previews (e.g. `sk-p••••••••1234`) and configuration status are exposed.
- The OpenAI-compatible proxy enforces `TOKENTRACK_PROXY_ALLOWED_HOSTS` (preventing SSRF / arbitrary upstream URL abuse), caps request bodies at `TOKENTRACK_PROXY_MAX_BODY_BYTES`, and never logs `Authorization` headers.
- Data exports (`GET /api/exports/*`) never include credentials or secrets, and clearing local usage data (`POST /api/settings/clear-usage`) requires explicit `confirm=true`.
