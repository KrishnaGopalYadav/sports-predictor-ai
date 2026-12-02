"""Persist leakage-safe match feature snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0004_feature_snap"
down_revision = "0003_learning_player"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feature_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("feature_set_version", sa.String(60), nullable=False),
        sa.Column("as_of", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_cutoff_at", sa.DateTime(timezone=True)),
        sa.Column("source_match_ids", sa.Text(), nullable=False),
        sa.Column("features", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("match_id", "feature_set_version", name="uq_feature_snapshot_match_version"),
    )
    op.create_index("ix_feature_snapshots_match_id", "feature_snapshots", ["match_id"])


def downgrade():
    op.drop_index("ix_feature_snapshots_match_id", table_name="feature_snapshots")
    op.drop_table("feature_snapshots")
