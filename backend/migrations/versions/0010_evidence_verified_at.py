"""Record evidence verification time to prevent retrospective feature leakage."""
from alembic import op
import sqlalchemy as sa

revision = "0010_evidence_verified_at"
down_revision = "0009_model_calibration"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("match_evidence", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("match_evidence", sa.Column("verified_by", sa.String(length=120), nullable=True))


def downgrade():
    op.drop_column("match_evidence", "verified_by")
    op.drop_column("match_evidence", "verified_at")
