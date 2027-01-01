# Security

- The API defaults to loopback (`127.0.0.1`) and only permits browser requests from the local dashboard origins.
- The initial API exposes a read-only health endpoint.
- Keep real `.env` files, SQLite databases, logs, and local virtual environments out of version control; `.gitignore` covers these paths and file types.
- `.env.example` contains placeholders only.
- Provider secrets are not accepted or stored by this foundation. macOS Keychain integration is planned with provider credential support.
- Local usage is not collected in Phase 1.
