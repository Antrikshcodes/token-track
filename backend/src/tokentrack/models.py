from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from tokentrack.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Provider(Base):
    __tablename__ = "providers"
    __table_args__ = (UniqueConstraint("name", name="uq_providers_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(60), nullable=False, default="unknown")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="available")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    models: Mapped[list[Model]] = relationship(back_populates="provider", cascade="all, delete-orphan")
    events: Mapped[list[UsageEvent]] = relationship(back_populates="provider")
    cost_rates: Mapped[list[CostRate]] = relationship(back_populates="provider")


class Model(Base):
    __tablename__ = "models"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_identifier", name="uq_models_provider_identifier"),
        Index("ix_models_provider_name", "provider_id", "model_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(180), nullable=False)
    model_identifier: Mapped[str] = mapped_column(String(240), nullable=False)
    model_type: Mapped[str] = mapped_column(String(60), nullable=False, default="unknown")
    is_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    family: Mapped[str | None] = mapped_column(String(120))
    parameter_size: Mapped[str | None] = mapped_column(String(60))
    quantization_level: Mapped[str | None] = mapped_column(String(60))
    model_format: Mapped[str | None] = mapped_column(String(60))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    digest: Mapped[str | None] = mapped_column(String(128))
    modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_installed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    provider: Mapped[Provider] = relationship(back_populates="models")
    events: Mapped[list[UsageEvent]] = relationship(back_populates="model")
    cost_rates: Mapped[list[CostRate]] = relationship(back_populates="model")


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("name", "agent_type", name="uq_agents_name_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_identifier: Mapped[str | None] = mapped_column(String(160), unique=True)
    agent_type: Mapped[str] = mapped_column(String(60), nullable=False, default="unknown")
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="available")
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_active_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    provider: Mapped[Provider | None] = relationship(foreign_keys=[provider_id])
    events: Mapped[list[UsageEvent]] = relationship(back_populates="agent")


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("name", name="uq_projects_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    project_identifier: Mapped[str | None] = mapped_column(String(180), unique=True)
    description: Mapped[str | None] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    events: Mapped[list[UsageEvent]] = relationship(back_populates="project")


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_sessions_duration_nonnegative"),
        CheckConstraint("active_duration_seconds IS NULL OR active_duration_seconds >= 0", name="ck_sessions_active_duration_nonnegative"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_sessions_ended_after_start"),
        Index("ix_sessions_started_at", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_identifier: Mapped[str | None] = mapped_column(String(180), unique=True)
    session_name: Mapped[str | None] = mapped_column(String(180))
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id", ondelete="SET NULL"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    active_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    events: Mapped[list[UsageEvent]] = relationship(back_populates="session")
    provider: Mapped[Provider | None] = relationship(foreign_keys=[provider_id])
    model: Mapped[Model | None] = relationship(foreign_keys=[model_id])
    agent: Mapped[Agent | None] = relationship(foreign_keys=[agent_id])
    project: Mapped[Project | None] = relationship(foreign_keys=[project_id])


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_usage_events_dedupe_key"),
        UniqueConstraint("provider_id", "external_event_id", name="uq_usage_events_provider_external_id"),
        CheckConstraint("input_tokens IS NULL OR input_tokens >= 0", name="ck_usage_input_nonnegative"),
        CheckConstraint("output_tokens IS NULL OR output_tokens >= 0", name="ck_usage_output_nonnegative"),
        CheckConstraint("cached_tokens IS NULL OR cached_tokens >= 0", name="ck_usage_cached_nonnegative"),
        CheckConstraint("reasoning_tokens IS NULL OR reasoning_tokens >= 0", name="ck_usage_reasoning_nonnegative"),
        CheckConstraint("total_tokens IS NULL OR total_tokens >= 0", name="ck_usage_total_nonnegative"),
        CheckConstraint("inference_duration_ms IS NULL OR inference_duration_ms >= 0", name="ck_usage_inference_nonnegative"),
        CheckConstraint("completed_at IS NULL OR completed_at >= started_at", name="ck_usage_completed_after_start"),
        Index("ix_usage_events_started_at", "started_at"),
        Index("ix_usage_events_provider_started", "provider_id", "started_at"),
        Index("ix_usage_events_model_started", "model_id", "started_at"),
        Index("ix_usage_events_project_started", "project_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    external_event_id: Mapped[str | None] = mapped_column(String(240))
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="RESTRICT"), nullable=False)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cached_tokens: Mapped[int | None] = mapped_column(Integer)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    inference_duration_ms: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tracking_source: Mapped[str] = mapped_column(String(60), nullable=False)
    accuracy_status: Mapped[str] = mapped_column(String(30), nullable=False)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    session: Mapped[Session] = relationship()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    provider: Mapped[Provider] = relationship(back_populates="events")
    model: Mapped[Model] = relationship(back_populates="events")
    agent: Mapped[Agent | None] = relationship(back_populates="events")
    project: Mapped[Project | None] = relationship(back_populates="events")
    session: Mapped[Session | None] = relationship(back_populates="events")


class ActivityEvent(Base):
    __tablename__ = "activity_events"
    __table_args__ = (
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_activity_duration_nonnegative"),
        Index("ix_activity_session_occurred", "session_id", "occurred_at"),
        Index("ix_activity_occurred_at", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    session: Mapped[Session | None] = relationship(foreign_keys=[session_id])
    agent: Mapped[Agent | None] = relationship(foreign_keys=[agent_id])
    project: Mapped[Project | None] = relationship(foreign_keys=[project_id])
    provider: Mapped[Provider | None] = relationship(foreign_keys=[provider_id])


class CostRate(Base):
    __tablename__ = "cost_rates"
    __table_args__ = (
        CheckConstraint("effective_until IS NULL OR effective_until > effective_from", name="ck_cost_rate_valid_period"),
        CheckConstraint("input_price_per_million >= 0", name="ck_cost_input_nonnegative"),
        CheckConstraint("output_price_per_million >= 0", name="ck_cost_output_nonnegative"),
        CheckConstraint("cached_input_price_per_million IS NULL OR cached_input_price_per_million >= 0", name="ck_cost_cached_nonnegative"),
        Index("ix_cost_rates_model_effective", "model_id", "effective_from", "effective_until"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    input_price_per_million: Mapped[Decimal] = mapped_column(Numeric(14, 8), nullable=False)
    output_price_per_million: Mapped[Decimal] = mapped_column(Numeric(14, 8), nullable=False)
    cached_input_price_per_million: Mapped[Decimal | None] = mapped_column(Numeric(14, 8))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider: Mapped[Provider] = relationship(back_populates="cost_rates")
    model: Mapped[Model | None] = relationship(back_populates="cost_rates")


class IntegrationState(Base):
    __tablename__ = "integration_states"
    __table_args__ = (UniqueConstraint("provider_name", name="uq_integration_states_provider_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(120), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="disconnected")
    version: Mapped[str | None] = mapped_column(String(60))
    installed_model_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_budgets_amount_positive"),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="ck_budgets_valid_dates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    period: Mapped[str] = mapped_column(String(30), nullable=False, default="monthly")
    start_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id", ondelete="SET NULL"))
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"))
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    provider: Mapped[Provider | None] = relationship(foreign_keys=[provider_id])
    project: Mapped[Project | None] = relationship(foreign_keys=[project_id])
    model: Mapped[Model | None] = relationship(foreign_keys=[model_id])
    agent: Mapped[Agent | None] = relationship(foreign_keys=[agent_id])


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_notifications_dedupe_key"),
        Index("ix_notifications_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_type: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(128), nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    budget_id: Mapped[int | None] = mapped_column(ForeignKey("budgets.id", ondelete="SET NULL"))
    provider_id: Mapped[int | None] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"))
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (UniqueConstraint("profile_key", name="uq_user_settings_profile_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_key: Mapped[str] = mapped_column(String(60), nullable=False, default="default")
    preferences: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
