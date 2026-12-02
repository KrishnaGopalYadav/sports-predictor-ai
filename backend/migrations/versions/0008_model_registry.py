"""Persist trained model candidates and champion versions."""
from alembic import op
import sqlalchemy as sa
revision = "0008_model_registry"
down_revision = "0007_live_rag_jobs"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("model_versions",
        sa.Column("id",sa.Integer(),primary_key=True),sa.Column("sport",sa.String(30),nullable=False),
        sa.Column("model_name",sa.String(120),nullable=False),sa.Column("model_version",sa.String(100),nullable=False,unique=True),
        sa.Column("feature_set_version",sa.String(60),nullable=False),sa.Column("classes_json",sa.Text(),nullable=False),\n        sa.Column("test_match_ids_json",sa.Text(),nullable=False),
        sa.Column("means_json",sa.Text(),nullable=False),sa.Column("scales_json",sa.Text(),nullable=False),
        sa.Column("coefficients_json",sa.Text(),nullable=False),sa.Column("intercepts_json",sa.Text(),nullable=False),
        sa.Column("temperature",sa.Float(),nullable=False,server_default="1.0"),sa.Column("train_count",sa.Integer(),nullable=False),
        sa.Column("test_count",sa.Integer(),nullable=False),sa.Column("log_loss",sa.Float(),nullable=False),
        sa.Column("brier_score",sa.Float(),nullable=False),sa.Column("status",sa.String(30),nullable=False,server_default="candidate"),
        sa.Column("train_cutoff",sa.DateTime(timezone=True),nullable=False),sa.Column("test_start",sa.DateTime(timezone=True),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_model_versions_sport","model_versions",["sport"])
    op.create_index("ix_model_versions_status","model_versions",["status"])

def downgrade():
    op.drop_index("ix_model_versions_status",table_name="model_versions")
    op.drop_index("ix_model_versions_sport",table_name="model_versions")
    op.drop_table("model_versions")
