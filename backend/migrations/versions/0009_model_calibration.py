"""Store chronological calibration split metadata for model versions."""
from alembic import op
import sqlalchemy as sa

revision = "0009_model_calibration"
down_revision = "0008_model_registry"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("model_versions", sa.Column("calibration_match_ids_json", sa.Text(), nullable=True))
    op.add_column("model_versions", sa.Column("calibration_count", sa.Integer(), nullable=True))
    op.add_column("model_versions", sa.Column("calibration_log_loss", sa.Float(), nullable=True))
    op.add_column("model_versions", sa.Column("calibration_brier", sa.Float(), nullable=True))
    op.add_column("model_versions", sa.Column("calibration_start", sa.DateTime(timezone=True), nullable=True))
    op.add_column("model_versions", sa.Column("calibration_cutoff", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("model_versions", "calibration_cutoff")
    op.drop_column("model_versions", "calibration_start")
    op.drop_column("model_versions", "calibration_brier")
    op.drop_column("model_versions", "calibration_log_loss")
    op.drop_column("model_versions", "calibration_count")
    op.drop_column("model_versions", "calibration_match_ids_json")
