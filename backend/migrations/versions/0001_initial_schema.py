"""Initial TokenTrack tracking schema."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "providers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("provider_type", sa.String(60), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_providers_name"),
    )
    op.create_table(
        "models",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("providers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_name", sa.String(180), nullable=False),
        sa.Column("model_identifier", sa.String(240), nullable=False),
        sa.Column("model_type", sa.String(60), nullable=False),
        sa.Column("is_local", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider_id", "model_identifier", name="uq_models_provider_identifier"),
    )
    op.create_index("ix_models_provider_name", "models", ["provider_id", "model_name"])
    op.create_table(
        "agents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("agent_type", sa.String(60), nullable=False),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("providers.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", "agent_type", name="uq_agents_name_type"),
    )
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name", name="uq_projects_name"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_name", sa.String(180)),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("providers.id", ondelete="SET NULL")),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("models.id", ondelete="SET NULL")),
        sa.Column("agent_id", sa.Integer(), sa.ForeignKey("agents.id", ondelete="SET NULL")),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="SET NULL")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_sessions_duration_nonnegative"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_sessions_ended_after_start"),
    )
    op.create_index("ix_sessions_started_at", "sessions", ["started_at"])
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("external_event_id", sa.String(240)),
        sa.Column("dedupe_key", sa.String(64), nullable=False),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("models.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("agent_id", sa.Integer(), sa.ForeignKey("agents.id", ondelete="SET NULL")),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="SET NULL")),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("sessions.id", ondelete="SET NULL")),
        sa.Column("input_tokens", sa.Integer()),
        sa.Column("output_tokens", sa.Integer()),
        sa.Column("cached_tokens", sa.Integer()),
        sa.Column("reasoning_tokens", sa.Integer()),
        sa.Column("total_tokens", sa.Integer()),
        sa.Column("inference_duration_ms", sa.Integer()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("tracking_source", sa.String(60), nullable=False),
        sa.Column("accuracy_status", sa.String(30), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dedupe_key", name="uq_usage_events_dedupe_key"),
        sa.UniqueConstraint("provider_id", "external_event_id", name="uq_usage_events_provider_external_id"),
        sa.CheckConstraint("input_tokens IS NULL OR input_tokens >= 0", name="ck_usage_input_nonnegative"),
        sa.CheckConstraint("output_tokens IS NULL OR output_tokens >= 0", name="ck_usage_output_nonnegative"),
        sa.CheckConstraint("cached_tokens IS NULL OR cached_tokens >= 0", name="ck_usage_cached_nonnegative"),
        sa.CheckConstraint("reasoning_tokens IS NULL OR reasoning_tokens >= 0", name="ck_usage_reasoning_nonnegative"),
        sa.CheckConstraint("total_tokens IS NULL OR total_tokens >= 0", name="ck_usage_total_nonnegative"),
        sa.CheckConstraint("inference_duration_ms IS NULL OR inference_duration_ms >= 0", name="ck_usage_inference_nonnegative"),
        sa.CheckConstraint("completed_at IS NULL OR completed_at >= started_at", name="ck_usage_completed_after_start"),
    )
    op.create_index("ix_usage_events_started_at", "usage_events", ["started_at"])
    op.create_index("ix_usage_events_provider_started", "usage_events", ["provider_id", "started_at"])
    op.create_index("ix_usage_events_model_started", "usage_events", ["model_id", "started_at"])
    op.create_index("ix_usage_events_project_started", "usage_events", ["project_id", "started_at"])
    op.create_table(
        "activity_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="ck_activity_duration_nonnegative"),
    )
    op.create_index("ix_activity_session_occurred", "activity_events", ["session_id", "occurred_at"])
    op.create_table(
        "cost_rates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.Integer(), sa.ForeignKey("providers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_id", sa.Integer(), sa.ForeignKey("models.id", ondelete="CASCADE")),
        sa.Column("input_price_per_million", sa.Numeric(14, 8), nullable=False),
        sa.Column("output_price_per_million", sa.Numeric(14, 8), nullable=False),
        sa.Column("cached_input_price_per_million", sa.Numeric(14, 8)),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True)),
        sa.CheckConstraint("effective_until IS NULL OR effective_until > effective_from", name="ck_cost_rate_valid_period"),
        sa.CheckConstraint("input_price_per_million >= 0", name="ck_cost_input_nonnegative"),
        sa.CheckConstraint("output_price_per_million >= 0", name="ck_cost_output_nonnegative"),
        sa.CheckConstraint("cached_input_price_per_million IS NULL OR cached_input_price_per_million >= 0", name="ck_cost_cached_nonnegative"),
    )
    op.create_index("ix_cost_rates_model_effective", "cost_rates", ["model_id", "effective_from", "effective_until"])


def downgrade() -> None:
    op.drop_index("ix_cost_rates_model_effective", table_name="cost_rates")
    op.drop_table("cost_rates")
    op.drop_index("ix_activity_session_occurred", table_name="activity_events")
    op.drop_table("activity_events")
    op.drop_index("ix_usage_events_project_started", table_name="usage_events")
    op.drop_index("ix_usage_events_model_started", table_name="usage_events")
    op.drop_index("ix_usage_events_provider_started", table_name="usage_events")
    op.drop_index("ix_usage_events_started_at", table_name="usage_events")
    op.drop_table("usage_events")
    op.drop_index("ix_sessions_started_at", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("projects")
    op.drop_table("agents")
    op.drop_index("ix_models_provider_name", table_name="models")
    op.drop_table("models")
    op.drop_table("providers")
