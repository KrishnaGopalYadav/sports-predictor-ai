"""Add login throttling and security audit events."""
from alembic import op
import sqlalchemy as sa
revision = "0014_account_security"
down_revision = "0013_accounts_saved_matches"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("login_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email_key", sa.String(64), nullable=False),
        sa.Column("ip_key", sa.String(64), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("email_key", "ip_key", name="uq_login_attempt_email_ip"))
    op.create_index("ix_login_attempts_email_key", "login_attempts", ["email_key"])
    op.create_index("ix_login_attempts_ip_key", "login_attempts", ["ip_key"])
    op.create_table("security_audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("email_key", sa.String(64)),
        sa.Column("ip_key", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_security_audit_events_user_id", "security_audit_events", ["user_id"])
    op.create_index("ix_security_audit_events_event_type", "security_audit_events", ["event_type"])
    op.create_index("ix_security_audit_events_created_at", "security_audit_events", ["created_at"])

def downgrade():
    for name in ("created_at", "event_type", "user_id"):
        op.drop_index(f"ix_security_audit_events_{name}", table_name="security_audit_events")
    op.drop_table("security_audit_events")
    op.drop_index("ix_login_attempts_ip_key", table_name="login_attempts")
    op.drop_index("ix_login_attempts_email_key", table_name="login_attempts")
    op.drop_table("login_attempts")
