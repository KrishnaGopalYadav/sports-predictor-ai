"""Player prediction and learning event persistence."""
from alembic import op
import sqlalchemy as sa

revision = "0003_learning_and_player_predictions"
down_revision = "0002_match_result_text"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "player_predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("player_id", sa.Integer(), sa.ForeignKey("players.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("metric", sa.String(40), nullable=False),
        sa.Column("expected_value", sa.Float(), nullable=False),
        sa.Column("threshold_probabilities", sa.Text(), nullable=False),
        sa.Column("feature_snapshot", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_player_predictions_match_id", "player_predictions", ["match_id"])
    op.create_index("ix_player_predictions_player_id", "player_predictions", ["player_id"])
    op.create_table(
        "learning_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="SET NULL")),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("dataset_kind", sa.String(30), nullable=False, server_default="real"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_learning_events_match_id", "learning_events", ["match_id"])
    op.create_index("ix_learning_events_event_type", "learning_events", ["event_type"])
    op.create_index("ix_learning_events_created_at", "learning_events", ["created_at"])


def downgrade():
    op.drop_index("ix_learning_events_created_at", table_name="learning_events")
    op.drop_index("ix_learning_events_event_type", table_name="learning_events")
    op.drop_index("ix_learning_events_match_id", table_name="learning_events")
    op.drop_table("learning_events")
    op.drop_index("ix_player_predictions_player_id", table_name="player_predictions")
    op.drop_index("ix_player_predictions_match_id", table_name="player_predictions")
    op.drop_table("player_predictions")
