"""Provider sync, live state, retrieval, background jobs and notifications."""
from alembic import op
import sqlalchemy as sa
revision = "0007_live_rag_jobs"
down_revision = "0006_match_evidence"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("provider_syncs",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("provider", sa.String(100), nullable=False),
        sa.Column("sport", sa.String(30), nullable=False), sa.Column("sync_type", sa.String(40), nullable=False),
        sa.Column("status", sa.String(30), nullable=False), sa.Column("records_seen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_created", sa.Integer(), nullable=False, server_default="0"), sa.Column("records_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detail", sa.Text(), nullable=False, server_default="{}"), sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_provider_syncs_provider", "provider_syncs", ["provider"])
    op.create_index("ix_provider_syncs_sport", "provider_syncs", ["sport"])
    op.create_table("live_events",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(100), nullable=False), sa.Column("external_event_id", sa.String(240), nullable=False),
        sa.Column("sequence_no", sa.Integer()), sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False), sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("match_id", "provider", "external_event_id", name="uq_live_event_provider_id"))
    op.create_index("ix_live_events_match_id", "live_events", ["match_id"])
    op.create_table("live_match_states",
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("provider", sa.String(100), nullable=False), sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False), sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False), sa.Column("stale_after_seconds", sa.Integer(), nullable=False, server_default="120"))
    op.create_table("live_prediction_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("state_version", sa.Integer(), nullable=False), sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("probability_home", sa.Float()), sa.Column("probability_draw", sa.Float()), sa.Column("probability_away", sa.Float()),
        sa.Column("feature_snapshot", sa.Text(), nullable=False), sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_live_prediction_snapshots_match_id", "live_prediction_snapshots", ["match_id"])
    op.create_table("research_documents",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("sport", sa.String(30), nullable=False),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="SET NULL")), sa.Column("title", sa.String(500), nullable=False),
        sa.Column("source_name", sa.String(200), nullable=False), sa.Column("source_url", sa.Text()),
        sa.Column("published_at", sa.DateTime(timezone=True)), sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False, unique=True), sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"))
    op.create_index("ix_research_documents_sport", "research_documents", ["sport"])
    op.create_index("ix_research_documents_match_id", "research_documents", ["match_id"])
    op.create_table("research_chunks",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("document_id", sa.Integer(), sa.ForeignKey("research_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False), sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_json", sa.Text()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_research_chunk_index"))
    op.create_index("ix_research_chunks_document_id", "research_chunks", ["document_id"])
    op.create_table("background_jobs",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("job_type", sa.String(100), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False, server_default="{}"), sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"), sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True)), sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("finished_at", sa.DateTime(timezone=True)))
    op.create_index("ix_background_jobs_job_type", "background_jobs", ["job_type"])
    op.create_index("ix_background_jobs_status", "background_jobs", ["status"])
    op.create_table("user_notifications",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id", ondelete="SET NULL")),
        sa.Column("notification_type", sa.String(80), nullable=False), sa.Column("title", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False), sa.Column("payload", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("read_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_user_notifications_match_id", "user_notifications", ["match_id"])

def downgrade():
    op.drop_table("user_notifications")
    op.drop_index("ix_background_jobs_status", table_name="background_jobs")
    op.drop_index("ix_background_jobs_job_type", table_name="background_jobs")
    op.drop_table("background_jobs")
    op.drop_index("ix_research_chunks_document_id", table_name="research_chunks")
    op.drop_table("research_chunks")
    op.drop_index("ix_research_documents_match_id", table_name="research_documents")
    op.drop_index("ix_research_documents_sport", table_name="research_documents")
    op.drop_table("research_documents")
    op.drop_index("ix_live_prediction_snapshots_match_id", table_name="live_prediction_snapshots")
    op.drop_table("live_prediction_snapshots")
    op.drop_table("live_match_states")
    op.drop_index("ix_live_events_match_id", table_name="live_events")
    op.drop_table("live_events")
    op.drop_index("ix_provider_syncs_sport", table_name="provider_syncs")
    op.drop_index("ix_provider_syncs_provider", table_name="provider_syncs")
    op.drop_table("provider_syncs")
