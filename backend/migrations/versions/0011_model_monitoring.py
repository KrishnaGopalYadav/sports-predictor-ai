"""Create rolling model monitoring and drift snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0011_model_monitoring"
down_revision = "0010_evidence_verified_at"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "model_monitoring_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("model_version_id", sa.Integer(), sa.ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sport", sa.String(length=30), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("log_loss", sa.Float(), nullable=True),
        sa.Column("brier_score", sa.Float(), nullable=True),
        sa.Column("accuracy", sa.Float(), nullable=True),
        sa.Column("expected_calibration_error", sa.Float(), nullable=True),
        sa.Column("baseline_log_loss", sa.Float(), nullable=True),
        sa.Column("baseline_brier_score", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("warning_reasons_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_model_monitoring_snapshots_model_version_id", "model_monitoring_snapshots", ["model_version_id"])
    op.create_index("ix_model_monitoring_snapshots_sport", "model_monitoring_snapshots", ["sport"])
    op.create_index("ix_model_monitoring_snapshots_status", "model_monitoring_snapshots", ["status"])


def downgrade():
    op.drop_index("ix_model_monitoring_snapshots_status", table_name="model_monitoring_snapshots")
    op.drop_index("ix_model_monitoring_snapshots_sport", table_name="model_monitoring_snapshots")
    op.drop_index("ix_model_monitoring_snapshots_model_version_id", table_name="model_monitoring_snapshots")
    op.drop_table("model_monitoring_snapshots")
