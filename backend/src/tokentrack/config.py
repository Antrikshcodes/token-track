from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./tokentrack.db"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    ollama_host: str = "127.0.0.1"
    ollama_port: int = 11434
    ollama_base_url: str | None = None
    ollama_timeout_seconds: float = 5.0
    ollama_generate_timeout_seconds: float = 120.0
    ollama_health_cache_seconds: float = 15.0
    ollama_monitor_enabled: bool = True
    ollama_monitor_interval_seconds: float = 30.0

    model_config = SettingsConfigDict(env_prefix="TOKENTRACK_", env_file=".env", extra="ignore")

    @property
    def resolved_ollama_url(self) -> str:
        if self.ollama_base_url:
            return self.ollama_base_url.rstrip("/")
        return f"http://{self.ollama_host}:{self.ollama_port}"


settings = Settings()
