"""Create per-user read receipts for shared in-app notifications."""
from alembic import op
import sqlalchemy as sa

revision = "0013_user_notification_reads"
down_revision = "0012_user_auth"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_notification_reads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("notification_id", sa.Integer(), sa.ForeignKey("user_notifications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "notification_id", name="uq_user_notification_read"),
    )
    op.create_index("ix_user_notification_reads_user_id", "user_notification_reads", ["user_id"])
    op.create_index("ix_user_notification_reads_notification_id", "user_notification_reads", ["notification_id"])


def downgrade():
    op.drop_index("ix_user_notification_reads_notification_id", table_name="user_notification_reads")
    op.drop_index("ix_user_notification_reads_user_id", table_name="user_notification_reads")
    op.drop_table("user_notification_reads")
