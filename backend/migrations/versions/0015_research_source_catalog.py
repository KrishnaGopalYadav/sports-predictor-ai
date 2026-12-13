"""Add approved research-feed catalog and entity-scoped retrieval metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0015_research_source_catalog"
down_revision = "0014_account_security"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("research_documents", sa.Column("competition_key", sa.String(200), nullable=True))
    op.add_column("research_documents", sa.Column("season_key", sa.String(100), nullable=True))
    op.add_column("research_documents", sa.Column("language", sa.String(24), nullable=True))
    op.add_column("research_documents", sa.Column("license_status", sa.String(24), nullable=False, server_default="unknown"))
    op.add_column("research_documents", sa.Column("reuse_policy", sa.String(32), nullable=False, server_default="metadata_only"))
    op.create_index("ix_research_documents_competition_key", "research_documents", ["competition_key"])
    op.create_index("ix_research_documents_season_key", "research_documents", ["season_key"])
    op.create_index("ix_research_documents_language", "research_documents", ["language"])
    op.create_index("ix_research_documents_license_status", "research_documents", ["license_status"])

    op.create_table("research_document_entities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("research_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_key", sa.String(240), nullable=False),
        sa.UniqueConstraint("document_id", "entity_type", "entity_key", name="uq_research_document_entity"))
    op.create_index("ix_research_document_entities_document_id", "research_document_entities", ["document_id"])
    op.create_index("ix_research_document_entities_entity_type", "research_document_entities", ["entity_type"])
    op.create_index("ix_research_document_entities_entity_key", "research_document_entities", ["entity_key"])

    op.create_table("research_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_name", sa.String(200), nullable=False),
        sa.Column("feed_url", sa.Text(), nullable=False, unique=True),
        sa.Column("hostname", sa.String(255), nullable=False),
        sa.Column("sport_scope", sa.String(30), nullable=False, server_default="all"),
        sa.Column("competition_key", sa.String(200)),
        sa.Column("season_key", sa.String(100)),
        sa.Column("language", sa.String(24)),
        sa.Column("entities_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("terms_url", sa.Text()),
        sa.Column("license_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("reviewed_by", sa.String(120)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("reuse_policy", sa.String(32), nullable=False, server_default="metadata_only"),
        sa.Column("crawl_interval_seconds", sa.Integer(), nullable=False, server_default="3600"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("next_crawl_at", sa.DateTime(timezone=True)),
        sa.Column("last_crawled_at", sa.DateTime(timezone=True)),
        sa.Column("etag", sa.String(500)),
        sa.Column("last_modified", sa.String(200)),
        sa.Column("last_http_status", sa.Integer()),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for column in ("hostname", "sport_scope", "competition_key", "license_status", "enabled", "next_crawl_at"):
        op.create_index(f"ix_research_sources_{column}", "research_sources", [column])


def downgrade():
    for column in ("next_crawl_at", "enabled", "license_status", "competition_key", "sport_scope", "hostname"):
        op.drop_index(f"ix_research_sources_{column}", table_name="research_sources")
    op.drop_table("research_sources")
    for column in ("entity_key", "entity_type", "document_id"):
        op.drop_index(f"ix_research_document_entities_{column}", table_name="research_document_entities")
    op.drop_table("research_document_entities")
    for column in ("license_status", "language", "season_key", "competition_key"):
        op.drop_index(f"ix_research_documents_{column}", table_name="research_documents")
    for column in ("reuse_policy", "license_status", "language", "season_key", "competition_key"):
        op.drop_column("research_documents", column)
