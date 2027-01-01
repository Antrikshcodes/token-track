"""Add Ollama model metadata columns and integration state table."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_ollama_integration"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("models") as batch_op:
        batch_op.add_column(sa.Column("family", sa.String(120), nullable=True))
        batch_op.add_column(sa.Column("parameter_size", sa.String(60), nullable=True))
        batch_op.add_column(sa.Column("quantization_level", sa.String(60), nullable=True))
        batch_op.add_column(sa.Column("model_format", sa.String(60), nullable=True))
        batch_op.add_column(sa.Column("size_bytes", sa.BigInteger(), nullable=True))
        batch_op.add_column(sa.Column("digest", sa.String(128), nullable=True))
        batch_op.add_column(sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("is_installed", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "integration_states",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_name", sa.String(120), nullable=False),
        sa.Column("endpoint", sa.String(240), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("version", sa.String(60), nullable=True),
        sa.Column("installed_model_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(500), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider_name", name="uq_integration_states_provider_name"),
    )


def downgrade() -> None:
    op.drop_table("integration_states")
    with op.batch_alter_table("models") as batch_op:
        batch_op.drop_column("last_seen_at")
        batch_op.drop_column("is_installed")
        batch_op.drop_column("modified_at")
        batch_op.drop_column("digest")
        batch_op.drop_column("size_bytes")
        batch_op.drop_column("model_format")
        batch_op.drop_column("quantization_level")
        batch_op.drop_column("parameter_size")
        batch_op.drop_column("family")
