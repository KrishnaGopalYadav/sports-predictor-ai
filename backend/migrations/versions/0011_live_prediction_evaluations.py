"""Persist evaluation results for completed live prediction snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0011_live_prediction_evaluations"
down_revision = "0010_evidence_verified_at"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "live_prediction_evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_id", sa.Integer(), sa.ForeignKey("live_prediction_snapshots.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sport", sa.String(length=30), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("actual_result", sa.String(length=20), nullable=False),
        sa.Column("predicted_result", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("log_loss", sa.Float(), nullable=False),
        sa.Column("brier_score", sa.Float(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_live_prediction_evaluations_snapshot_id", "live_prediction_evaluations", ["snapshot_id"])
    op.create_index("ix_live_prediction_evaluations_match_id", "live_prediction_evaluations", ["match_id"])
    op.create_index("ix_live_prediction_evaluations_sport", "live_prediction_evaluations", ["sport"])
    op.create_index("ix_live_prediction_evaluations_model_version", "live_prediction_evaluations", ["model_version"])


def downgrade():
    op.drop_index("ix_live_prediction_evaluations_model_version", table_name="live_prediction_evaluations")
    op.drop_index("ix_live_prediction_evaluations_sport", table_name="live_prediction_evaluations")
    op.drop_index("ix_live_prediction_evaluations_match_id", table_name="live_prediction_evaluations")
    op.drop_index("ix_live_prediction_evaluations_snapshot_id", table_name="live_prediction_evaluations")
    op.drop_table("live_prediction_evaluations")
