"""TokenTrack Command Line Interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import httpx


def _format_num(value: int | float | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:,.1f}"
    return f"{value:,}"


class CliClient:
    def __init__(self, base_url: str, *, timeout: float = 10.0, transport: httpx.BaseTransport | None = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport

    def request(self, method: str, path: str, *, json_body: Any = None) -> Any:
        try:
            with httpx.Client(base_url=self.base_url, timeout=self.timeout, transport=self._transport) as client:
                resp = client.request(method, path, json=json_body)
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Could not connect to TokenTrack at {self.base_url}. "
                f"Ensure the local API is running (uvicorn tokentrack.main:app). Details: {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise RuntimeError(f"TokenTrack API returned HTTP {resp.status_code}: {resp.text}")
        return resp.json()


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, default=str))


def cmd_status(client: CliClient, args: argparse.Namespace) -> int:
    health = client.request("GET", "/api/health")
    ollama = client.request("GET", "/api/ollama/status")
    if args.json:
        _print_json({"health": health, "ollama": ollama})
        return 0
    print(f"TokenTrack API: {health.get('status')} (database_ready={health.get('database_ready')})")
    print(f"Ollama:         {ollama.get('status')} ({ollama.get('endpoint')}) · {ollama.get('installed_model_count', 0)} models")
    return 0


def cmd_usage(client: CliClient, args: argparse.Namespace) -> int:
    overview = client.request("GET", "/api/analytics/overview")
    if args.json:
        _print_json(overview)
        return 0
    print("TokenTrack Usage Overview")
    print(f"  Requests:      {_format_num(overview.get('event_count'))}")
    print(f"  Total tokens:  {_format_num(overview.get('total_tokens'))}")
    print(f"  Input tokens:  {_format_num(overview.get('input_tokens'))}")
    print(f"  Output tokens: {_format_num(overview.get('output_tokens'))}")
    print(f"  Sessions:      {_format_num(overview.get('session_count'))}")
    return 0


def cmd_providers(client: CliClient, args: argparse.Namespace) -> int:
    cloud = client.request("GET", "/api/providers")
    ollama = client.request("GET", "/api/ollama/status")
    if args.json:
        _print_json({"ollama": ollama, "cloud": cloud})
        return 0
    print(f"Ollama (local): {ollama.get('status')} · {ollama.get('endpoint')} · {ollama.get('installed_model_count', 0)} models")
    for p in cloud:
        cred = p.get("masked_key") if p.get("configured") else "not configured"
        print(f"{p.get('display_name')} ({p.get('provider_id')}): {p.get('status')} · key={cred} · tokens={_format_num(p.get('total_tokens'))}")
    return 0


def cmd_agents(client: CliClient, args: argparse.Namespace) -> int:
    agents = client.request("GET", "/api/agents")
    if args.json:
        _print_json(agents)
        return 0
    if not agents:
        print("No agents registered.")
        return 0
    for a in agents:
        print(f"{a.get('name')} [{a.get('agent_type')}] · provider={a.get('provider') or '—'} · reqs={a.get('total_requests')} · tokens={_format_num(a.get('total_tokens'))}")
    return 0


def cmd_projects(client: CliClient, args: argparse.Namespace) -> int:
    projects = client.request("GET", "/api/projects")
    if args.json:
        _print_json(projects)
        return 0
    if not projects:
        print("No projects found.")
        return 0
    for p in projects:
        print(f"{p.get('name')} ({p.get('status')}) · reqs={p.get('total_requests')} · tokens={_format_num(p.get('total_tokens'))}")
    return 0


def cmd_sessions(client: CliClient, args: argparse.Namespace) -> int:
    data = client.request("GET", "/api/sessions")
    if args.json:
        _print_json(data)
        return 0
    items = data.get("items", [])
    if not items:
        print("No sessions recorded.")
        return 0
    for s in items:
        print(f"#{s.get('id')} {s.get('session_name')} [{s.get('status')}] · active={s.get('active_duration_seconds')}s · tokens={_format_num(s.get('total_tokens'))}")
    return 0


def cmd_doctor(client: CliClient, args: argparse.Namespace) -> int:
    checks: list[dict[str, Any]] = []
    try:
        health = client.request("GET", "/api/health")
        checks.append({"check": "api_health", "ok": health.get("status") == "ok", "detail": health})
    except RuntimeError as exc:
        checks.append({"check": "api_health", "ok": False, "detail": str(exc)})
        if args.json:
            _print_json({"ok": False, "checks": checks})
        else:
            print(f"[FAIL] api_health: {exc}", file=sys.stderr)
        return 1

    ollama = client.request("GET", "/api/ollama/status")
    checks.append({"check": "ollama", "ok": bool(ollama.get("reachable")), "detail": ollama.get("status")})
    providers = client.request("GET", "/api/providers")
    configured = [p["provider_id"] for p in providers if p.get("configured")]
    checks.append({"check": "cloud_credentials", "ok": True, "detail": f"configured={configured}"})

    if args.json:
        _print_json({"ok": all(c["ok"] for c in checks if c["check"] == "api_health"), "checks": checks})
        return 0

    for c in checks:
        tag = "OK" if c["ok"] else "WARN"
        print(f"[{tag}] {c['check']}: {c['detail']}")
    return 0


def cmd_import(client: CliClient, args: argparse.Namespace) -> int:
    file_path = Path(args.file)
    if not file_path.exists():
        raise RuntimeError(f"File not found: {file_path}")
    fmt = args.format
    if not fmt:
        ext = file_path.suffix.lower().lstrip(".")
        if ext in ("json", "jsonl", "csv"):
            fmt = ext
        else:
            raise RuntimeError("Could not infer format from extension; pass --format json|jsonl|csv.")
    content = file_path.read_text(encoding="utf-8")
    endpoint = "/api/imports/preview" if args.preview else "/api/imports/commit"
    res = client.request("POST", endpoint, json_body={"format": fmt, "content": content, "source_name": file_path.name})
    if args.json:
        _print_json(res)
        return 0
    print(f"Import ({'preview' if args.preview else 'commit'}) for {file_path.name} [{fmt}]:")
    print(f"  Valid:      {res.get('valid_count', 0)}")
    print(f"  Invalid:    {res.get('invalid_count', 0)}")
    print(f"  Duplicates: {res.get('duplicate_count', 0)}")
    if not args.preview:
        print(f"  Imported:   {res.get('imported_count', 0)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tokentrack", description="TokenTrack local AI usage CLI")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="TokenTrack API base URL")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("status", "usage", "providers", "agents", "projects", "sessions", "doctor"):
        sub.add_parser(name)

    imp = sub.add_parser("import", help="Preview or import JSON/JSONL/CSV usage files")
    imp.add_argument("file", help="Path to JSON, JSONL, or CSV file")
    imp.add_argument("--format", choices=["json", "jsonl", "csv"], default=None)
    imp.add_argument("--preview", action="store_true", help="Validate without persisting")
    return parser


def main(argv: list[str] | None = None, *, client: CliClient | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cli_client = client or CliClient(args.base_url)
    handlers = {
        "status": cmd_status,
        "usage": cmd_usage,
        "providers": cmd_providers,
        "agents": cmd_agents,
        "projects": cmd_projects,
        "sessions": cmd_sessions,
        "doctor": cmd_doctor,
        "import": cmd_import,
    }
    try:
        return handlers[args.command](cli_client, args)
    except RuntimeError as exc:
        if args.json:
            _print_json({"error": str(exc)})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
