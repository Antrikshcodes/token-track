# Contributing to TokenTrack

1. Fork and clone the repository.
2. Run `./scripts/setup.sh` to install backend, SDK, and frontend dependencies.
3. Run checks before opening a PR:
   - Backend + SDK: `cd backend && .venv/bin/pytest ../sdk/tests tests`
   - Frontend: `cd frontend && npm test && npm run lint && npm run build`
4. Never commit `.env` files, API keys, or local `.db`/`.sqlite` files.
5. Follow conventional commit messages (`feat:`, `fix:`, `test:`, `docs:`, `perf:`).
