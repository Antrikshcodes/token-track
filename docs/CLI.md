# TokenTrack CLI

The `tokentrack` command-line interface interacts with the local TokenTrack API (`http://127.0.0.1:8000` by default).

## Commands

- `tokentrack status` — API health and Ollama runtime status
- `tokentrack usage` — total tokens, input/output tokens, requests, and sessions
- `tokentrack providers` — Ollama and configured cloud provider status (keys remain masked)
- `tokentrack agents` — registered agents and usage totals
- `tokentrack projects` — project usage summaries
- `tokentrack sessions` — active and historical AI sessions
- `tokentrack doctor` — local connectivity diagnostics
- `tokentrack import <file> [--format json|jsonl|csv] [--preview]` — validate or import usage files

Pass `--json` to any command for machine-readable output, or `--base-url` to target a custom local port.
