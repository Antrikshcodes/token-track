"""Extend agents, projects, sessions, and activity_events for Phase 5."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_agent_time_intelligence"
down_revision: Union[str, None] = "0002_ollama_integration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("agents") as batch_op:
        batch_op.add_column(sa.Column("agent_identifier", sa.String(160), nullable=True))
        batch_op.add_column(sa.Column("description", sa.String(1000), nullable=True))
        batch_op.add_column(sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint("uq_agents_identifier", ["agent_identifier"])

    with op.batch_alter_table("projects") as batch_op:
        batch_op.add_column(sa.Column("project_identifier", sa.String(180), nullable=True))
        batch_op.add_column(sa.Column("status", sa.String(30), nullable=False, server_default="active"))
        batch_op.create_unique_constraint("uq_projects_identifier", ["project_identifier"])

    with op.batch_alter_table("sessions") as batch_op:
        batch_op.add_column(sa.Column("session_identifier", sa.String(180), nullable=True))
        batch_op.add_column(sa.Column("status", sa.String(30), nullable=False, server_default="active"))
        batch_op.add_column(sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("active_duration_seconds", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_unique_constraint("uq_sessions_identifier", ["session_identifier"])
        batch_op.create_check_constraint(
            "ck_sessions_active_duration_nonnegative",
            "active_duration_seconds IS NULL OR active_duration_seconds >= 0",
        )

    with op.batch_alter_table("activity_events") as batch_op:
        batch_op.alter_column("session_id", existing_type=sa.Integer(), nullable=True)
        batch_op.add_column(sa.Column("agent_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("project_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("provider_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("description", sa.String(500), nullable=True))
        batch_op.create_foreign_key("fk_activity_agent", "agents", ["agent_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_activity_project", "projects", ["project_id"], ["id"], ondelete="SET NULL")
        batch_op.create_foreign_key("fk_activity_provider", "providers", ["provider_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_activity_occurred_at", "activity_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_activity_occurred_at", table_name="activity_events")
    with op.batch_alter_table("activity_events") as batch_op:
        batch_op.drop_constraint("fk_activity_provider", type_="foreignkey")
        batch_op.drop_constraint("fk_activity_project", type_="foreignkey")
        batch_op.drop_constraint("fk_activity_agent", type_="foreignkey")
        batch_op.drop_column("description")
        batch_op.drop_column("provider_id")
        batch_op.drop_column("project_id")
        batch_op.drop_column("agent_id")
        batch_op.alter_column("session_id", existing_type=sa.Integer(), nullable=False)

    with op.batch_alter_table("sessions") as batch_op:
        batch_op.drop_constraint("ck_sessions_active_duration_nonnegative", type_="check")
        batch_op.drop_constraint("uq_sessions_identifier", type_="unique")
        batch_op.drop_column("last_activity_at")
        batch_op.drop_column("active_duration_seconds")
        batch_op.drop_column("paused_at")
        batch_op.drop_column("status")
        batch_op.drop_column("session_identifier")

    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_constraint("uq_projects_identifier", type_="unique")
        batch_op.drop_column("status")
        batch_op.drop_column("project_identifier")

    with op.batch_alter_table("agents") as batch_op:
        batch_op.drop_constraint("uq_agents_identifier", type_="unique")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("last_active_at")
        batch_op.drop_column("first_seen_at")
        batch_op.drop_column("description")
        batch_op.drop_column("agent_identifier")
