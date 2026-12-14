"""Add queryable cricket format, gender and innings configuration metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0016_cricket_match_metadata"
down_revision = "0015_research_source_catalog"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("matches", sa.Column("match_format", sa.String(length=20), nullable=True))
    op.add_column("matches", sa.Column("gender", sa.String(length=10), nullable=True))
    op.add_column("matches", sa.Column("team_type", sa.String(length=20), nullable=True))
    op.add_column("matches", sa.Column("balls_per_over", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("scheduled_overs", sa.Integer(), nullable=True))
    op.add_column("matches", sa.Column("match_end_date", sa.Date(), nullable=True))
    op.add_column("cricket_innings", sa.Column("is_super_over", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_matches_match_format", "matches", ["match_format"])
    op.create_index("ix_matches_gender", "matches", ["gender"])
    op.create_index("ix_matches_sport_format_gender", "matches", ["sport", "match_format", "gender"])


def downgrade():
    op.drop_index("ix_matches_sport_format_gender", table_name="matches")
    op.drop_index("ix_matches_gender", table_name="matches")
    op.drop_index("ix_matches_match_format", table_name="matches")
    op.drop_column("cricket_innings", "is_super_over")
    op.drop_column("matches", "match_end_date")
    op.drop_column("matches", "scheduled_overs")
    op.drop_column("matches", "balls_per_over")
    op.drop_column("matches", "team_type")
    op.drop_column("matches", "gender")
    op.drop_column("matches", "match_format")
