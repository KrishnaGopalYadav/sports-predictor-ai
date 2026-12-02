"""Create the shared sports domain schema before sport-specific tables."""
from alembic import op
import sqlalchemy as sa

revision = "0000_core_schema"
down_revision = None
branch_labels = None
depends_on = None

sport_enum = sa.Enum("cricket", "football", name="sport")
match_status_enum = sa.Enum("scheduled", "live", "completed", "cancelled", name="matchstatus")


def upgrade():
    bind = op.get_bind()
    sport_enum.create(bind, checkfirst=True)
    match_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sport_enum, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("short_name", sa.String(50)),
        sa.Column("country", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("sport", "name", name="uq_team_sport_name"),
    )
    op.create_index("ix_teams_sport", "teams", ["sport"])

    op.create_table(
        "players",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sport_enum, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id")),
        sa.Column("role", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_players_sport", "players", ["sport"])

    op.create_table(
        "venues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sport_enum, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("city", sa.String(100)),
        sa.Column("country", sa.String(100)),
    )
    op.create_table(
        "competitions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sport_enum, nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("season", sa.String(100)),
    )
    op.create_index("ix_competitions_sport", "competitions", ["sport"])

    op.create_table(
        "matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sport", sport_enum, nullable=False),
        sa.Column("external_id", sa.String(200)),
        sa.Column("competition_id", sa.Integer(), sa.ForeignKey("competitions.id")),
        sa.Column("venue_id", sa.Integer(), sa.ForeignKey("venues.id")),
        sa.Column("home_team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("away_team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", match_status_enum, nullable=False, server_default="scheduled"),
        sa.Column("result", sa.String(50)),
        sa.Column("raw_payload", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_matches_sport", "matches", ["sport"])
    op.create_index("ix_matches_external_id", "matches", ["external_id"])
    op.create_index("ix_matches_scheduled_at", "matches", ["scheduled_at"])
    op.create_index("ix_matches_status", "matches", ["status"])

    op.create_table(
        "match_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("external_id", sa.String(200)),
        sa.Column("sequence_no", sa.Integer()),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True)),
        sa.Column("payload", sa.Text()),
    )
    op.create_index("ix_match_events_match_id", "match_events", ["match_id"])

    op.create_table(
        "predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id"), nullable=False),
        sa.Column("model_version", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("feature_snapshot", sa.Text()),
        sa.Column("probability_home", sa.Float()),
        sa.Column("probability_draw", sa.Float()),
        sa.Column("probability_away", sa.Float()),
        sa.Column("actual_result", sa.String(50)),
        sa.Column("log_loss", sa.Float()),
        sa.Column("brier_score", sa.Float()),
    )
    op.create_index("ix_predictions_match_id", "predictions", ["match_id"])
    op.create_index("ix_predictions_created_at", "predictions", ["created_at"])


def downgrade():
    op.drop_index("ix_predictions_created_at", table_name="predictions")
    op.drop_index("ix_predictions_match_id", table_name="predictions")
    op.drop_table("predictions")
    op.drop_index("ix_match_events_match_id", table_name="match_events")
    op.drop_table("match_events")
    op.drop_index("ix_matches_status", table_name="matches")
    op.drop_index("ix_matches_scheduled_at", table_name="matches")
    op.drop_index("ix_matches_external_id", table_name="matches")
    op.drop_index("ix_matches_sport", table_name="matches")
    op.drop_table("matches")
    op.drop_index("ix_competitions_sport", table_name="competitions")
    op.drop_table("competitions")
    op.drop_table("venues")
    op.drop_index("ix_players_sport", table_name="players")
    op.drop_table("players")
    op.drop_index("ix_teams_sport", table_name="teams")
    op.drop_table("teams")
    match_status_enum.drop(op.get_bind(), checkfirst=True)
    sport_enum.drop(op.get_bind(), checkfirst=True)
