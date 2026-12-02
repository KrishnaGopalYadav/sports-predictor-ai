"""Persist chronological Elo walk-forward backtests."""
from alembic import op
import sqlalchemy as sa

revision = "0005_elo_backtest"
down_revision = "0004_feature_snap"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "backtest_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("model_version", sa.String(80), nullable=False),
        sa.Column("parameters", sa.Text(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("log_loss", sa.Float()),
        sa.Column("brier_score", sa.Float()),
        sa.Column("ratings_after", sa.Text(), nullable=False),
        sa.Column("source_cutoff_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_backtest_runs_sport", "backtest_runs", ["sport"])
    op.create_table(
        "backtest_predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("backtest_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actual_result", sa.String(20), nullable=False),
        sa.Column("probabilities", sa.Text(), nullable=False),
        sa.Column("home_rating_before", sa.Float(), nullable=False),
        sa.Column("away_rating_before", sa.Float(), nullable=False),
        sa.UniqueConstraint("run_id", "match_id", name="uq_backtest_prediction_run_match"),
    )
    op.create_index("ix_backtest_predictions_run_id", "backtest_predictions", ["run_id"])


def downgrade():
    op.drop_index("ix_backtest_predictions_run_id", table_name="backtest_predictions")
    op.drop_table("backtest_predictions")
    op.drop_index("ix_backtest_runs_sport", table_name="backtest_runs")
    op.drop_table("backtest_runs")
