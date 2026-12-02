"""Persist provenance-aware match evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0006_match_evidence"
down_revision = "0005_elo_backtest"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "match_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("evidence_type", sa.String(60), nullable=False),
        sa.Column("subject_type", sa.String(30), nullable=False),
        sa.Column("subject_key", sa.String(200)),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("source_external_id", sa.String(240)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("content_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_match_evidence_match_id", "match_evidence", ["match_id"])
    op.create_index("ix_match_evidence_evidence_type", "match_evidence", ["evidence_type"])
    op.create_index("ix_match_evidence_status", "match_evidence", ["status"])


def downgrade():
    op.drop_index("ix_match_evidence_status", table_name="match_evidence")
    op.drop_index("ix_match_evidence_evidence_type", table_name="match_evidence")
    op.drop_index("ix_match_evidence_match_id", table_name="match_evidence")
    op.drop_table("match_evidence")
