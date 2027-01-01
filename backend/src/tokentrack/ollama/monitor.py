"""Connection health monitor and background lifecycle for Ollama."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from tokentrack.config import settings
from tokentrack.database import SessionLocal
from tokentrack.models import IntegrationState
from tokentrack.ollama.client import OllamaClient
from tokentrack.ollama.interfaces import OllamaConnectionStatus, OllamaEndpointConfig, OllamaHealthStatus

logger = logging.getLogger(__name__)
OLLAMA_PROVIDER_NAME = "Ollama"


class OllamaConnectionMonitor:
    """Monitors Ollama availability with health caching, recovery detection, and optional background polling."""

    def __init__(
        self,
        client: OllamaClient | None = None,
        *,
        health_cache_seconds: float | None = None,
        poll_interval_seconds: float | None = None,
        on_recover=None,
    ):
        self.client = client or OllamaClient()
        self.health_cache_seconds = settings.ollama_health_cache_seconds if health_cache_seconds is None else health_cache_seconds
        self.poll_interval_seconds = settings.ollama_monitor_interval_seconds if poll_interval_seconds is None else poll_interval_seconds
        self._on_recover = on_recover
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_health: OllamaHealthStatus | None = None
        self._last_status: OllamaConnectionStatus = "disconnected"
        self._last_synced_at: datetime | None = None
        self._installed_model_count: int = 0

    def configure_endpoint(self, config: OllamaEndpointConfig) -> None:
        with self._lock:
            self.client = OllamaClient(config, transport=self.client._transport)
            self._last_health = None

    def check_health(self, *, force: bool = False, db: Session | None = None) -> tuple[OllamaHealthStatus, bool]:
        """Return (health_status, recovered_from_offline)."""
        now = datetime.now(timezone.utc)
        with self._lock:
            if (
                not force
                and self._last_health is not None
                and (now - self._last_health.checked_at).total_seconds() < self.health_cache_seconds
            ):
                return self._last_health, False
            previous_status = self._last_status

        health = self.client.check_health()
        recovered = previous_status != "connected" and health.status == "connected"

        with self._lock:
            self._last_health = health
            self._last_status = health.status

        if db is not None:
            self.persist_state(db, health=health)

        return health, recovered

    def persist_state(
        self,
        db: Session,
        *,
        health: OllamaHealthStatus | None = None,
        installed_model_count: int | None = None,
        synced_at: datetime | None = None,
        error: str | None = None,
    ) -> IntegrationState:
        state = db.scalar(select(IntegrationState).where(IntegrationState.provider_name == OLLAMA_PROVIDER_NAME))
        if state is None:
            state = IntegrationState(
                provider_name=OLLAMA_PROVIDER_NAME,
                endpoint=health.endpoint if health else self.client.endpoint,
                status=health.status if health else "disconnected",
            )
            db.add(state)

        if health is not None:
            state.endpoint = health.endpoint
            state.status = health.status
            state.version = health.version or state.version
            state.last_checked_at = health.checked_at
            state.last_error = health.error
        if installed_model_count is not None:
            state.installed_model_count = installed_model_count
            with self._lock:
                self._installed_model_count = installed_model_count
        if synced_at is not None:
            state.last_synced_at = synced_at
            with self._lock:
                self._last_synced_at = synced_at
        if error is not None:
            state.last_error = error

        db.commit()
        db.refresh(state)
        return state

    def run_once(self) -> OllamaHealthStatus:
        with SessionLocal() as db:
            health, recovered = self.check_health(force=True, db=db)
            if recovered and self._on_recover is not None:
                try:
                    self._on_recover(db, self.client)
                except Exception as exc:  # pragma: no cover - defensive logging
                    logger.warning("Ollama recovery sync failed: %s", exc)
            return health

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="ollama-monitor", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._thread = None

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.debug("Ollama background monitor iteration failed: %s", exc)
            self._stop_event.wait(self.poll_interval_seconds)
