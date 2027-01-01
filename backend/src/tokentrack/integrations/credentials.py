"""Secure local credential management for cloud AI providers."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from tokentrack.config import settings

CredentialSource = Literal["env", "local_store", "none"]

_ENV_VARS: dict[str, tuple[str, ...]] = {
    "openai": ("TOKENTRACK_OPENAI_API_KEY", "OPENAI_API_KEY"),
    "anthropic": ("TOKENTRACK_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    "gemini": ("TOKENTRACK_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"),
}

_BASE_URL_ATTRS: dict[str, str] = {
    "openai": "openai_base_url",
    "anthropic": "anthropic_base_url",
    "gemini": "gemini_base_url",
}


def mask_secret(secret: str | None) -> str | None:
    """Return a non-reversible masked representation of an API key."""
    if not secret:
        return None
    clean = secret.strip()
    if len(clean) <= 8:
        return "•" * len(clean)
    return f"{clean[:4]}{'•' * 8}{clean[-4:]}"


@dataclass(slots=True)
class CredentialStatus:
    provider: str
    configured: bool
    masked_key: str | None
    source: CredentialSource
    base_url: str | None = None


class CredentialManager:
    """Resolves and stores provider API keys without ever exposing raw secrets."""

    def __init__(self, store_path: Path | None = None):
        if store_path is not None:
            self.store_path = store_path
        elif settings.credentials_path:
            self.store_path = Path(settings.credentials_path)
        else:
            self.store_path = Path.home() / ".config" / "tokentrack" / "credentials.json"

    def _read_store(self) -> dict[str, dict[str, str]]:
        if not self.store_path.exists():
            return {}
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_store(self, data: dict[str, dict[str, str]]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.store_path.parent, 0o700)
        except OSError:
            pass
        self.store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(self.store_path, 0o600)
        except OSError:
            pass

    def _env_key(self, provider_id: str) -> str | None:
        key_id = provider_id.casefold()
        settings_val = getattr(settings, f"{key_id}_api_key", None)
        if isinstance(settings_val, str) and settings_val.strip():
            return settings_val.strip()
        for env_name in _ENV_VARS.get(key_id, ()):
            val = os.environ.get(env_name)
            if val and val.strip():
                return val.strip()
        return None

    def get_secret(self, provider_id: str) -> tuple[str | None, CredentialSource, str | None]:
        """Internal use only: returns (raw_api_key, source, base_url)."""
        key_id = provider_id.casefold()
        env_base = getattr(settings, _BASE_URL_ATTRS.get(key_id, ""), None)
        store_entry = self._read_store().get(key_id, {})
        store_key = store_entry.get("api_key") if isinstance(store_entry, dict) else None
        store_base = store_entry.get("base_url") if isinstance(store_entry, dict) else None

        if isinstance(store_key, str) and store_key.strip():
            return store_key.strip(), "local_store", store_base or env_base

        env_key = self._env_key(key_id)
        if env_key:
            return env_key, "env", store_base or env_base

        return None, "none", store_base or env_base

    def get_status(self, provider_id: str) -> CredentialStatus:
        secret, source, base_url = self.get_secret(provider_id)
        return CredentialStatus(
            provider=provider_id.casefold(),
            configured=bool(secret),
            masked_key=mask_secret(secret),
            source=source,
            base_url=base_url,
        )

    def set_credential(self, provider_id: str, api_key: str, *, base_url: str | None = None) -> CredentialStatus:
        clean = api_key.strip()
        if not clean:
            raise ValueError("API key must not be blank.")
        key_id = provider_id.casefold()
        data = self._read_store()
        entry: dict[str, str] = {"api_key": clean}
        if base_url and base_url.strip():
            entry["base_url"] = base_url.strip().rstrip("/")
        data[key_id] = entry
        self._write_store(data)
        return self.get_status(key_id)

    def clear_credential(self, provider_id: str) -> CredentialStatus:
        key_id = provider_id.casefold()
        data = self._read_store()
        if key_id in data:
            del data[key_id]
            self._write_store(data)
        return self.get_status(key_id)
