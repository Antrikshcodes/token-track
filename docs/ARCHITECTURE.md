# Architecture

TokenTrack uses a browser dashboard and a separately runnable Python service. The browser is a client and is not required for the collector to operate. SQLite is the local source of truth; provider adapters will normalize verified, estimated, imported, and unavailable usage into a common event model.

```text
Next.js dashboard ── localhost HTTP ── FastAPI service ── SQLite
                                         └── provider adapters (later phases)
```

The initial repository keeps the frontend and backend in sibling directories to allow independent tooling and releases. The API binds to loopback by default. No provider credentials or usage data are included in the initial scaffold.
