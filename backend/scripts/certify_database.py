"""Read-only PostgreSQL/SQLite database certification report.

This command never runs migrations, creates tables, or changes application rows.
It reports the current database revision and observed row counts only.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.database import engine


EXPECTED_TABLES = {
    "alembic_version",
    "matches",
    "teams",
    "players",
    "competitions",
    "venues",
    "match_events",
    "external_identities",
    "cricket_innings",
    "cricket_batting_performances",
    "cricket_bowling_performances",
    "player_team_affiliations",
    "football_match_stats",
    "football_player_match_stats",
}

COUNT_TABLES = sorted(EXPECTED_TABLES - {"alembic_version"})


def certify() -> dict[str, Any]:
    """Inspect the configured database in a read-only transaction."""
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "database_dialect": engine.dialect.name,
        "read_only": True,
        "connection": "unknown",
        "alembic_revisions": [],
        "missing_expected_tables": [],
        "row_counts": {},
        "match_counts_by_sport_and_status": [],
        "provider_identity_counts": [],
        "duplicate_provider_identities": None,
        "warnings": [],
        "errors": [],
    }

    try:
        with engine.connect() as connection:
            if engine.dialect.name == "postgresql":
                # Must be the first statement in this transaction.
                connection.execute(text("SET TRANSACTION READ ONLY"))
            elif engine.dialect.name == "sqlite":
                connection.exec_driver_sql("PRAGMA query_only = ON")

            report["connection"] = "ok"
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            report["missing_expected_tables"] = sorted(EXPECTED_TABLES - tables)

            if "alembic_version" in tables:
                report["alembic_revisions"] = [
                    row[0] for row in connection.execute(
                        text("SELECT version_num FROM alembic_version ORDER BY version_num")
                    ).fetchall()
                ]
            else:
                report["errors"].append("alembic_version table is missing")

            preparer = connection.dialect.identifier_preparer
            for table in COUNT_TABLES:
                if table not in tables:
                    report["row_counts"][table] = None
                    continue
                quoted = preparer.quote(table)
                report["row_counts"][table] = int(
                    connection.execute(text(f"SELECT COUNT(*) FROM {quoted}")).scalar_one()
                )

            if "matches" in tables and {"sport", "status"} <= {
                column["name"] for column in inspector.get_columns("matches")
            }:
                rows = connection.execute(text(
                    "SELECT sport, status, COUNT(*) AS records "
                    "FROM matches GROUP BY sport, status ORDER BY sport, status"
                )).mappings().all()
                report["match_counts_by_sport_and_status"] = [
                    dict(row) for row in rows
                ]

            if "external_identities" in tables:
                rows = connection.execute(text(
                    "SELECT provider, sport, entity_type, COUNT(*) AS records "
                    "FROM external_identities "
                    "GROUP BY provider, sport, entity_type "
                    "ORDER BY provider, sport, entity_type"
                )).mappings().all()
                report["provider_identity_counts"] = [dict(row) for row in rows]

                duplicate_groups = connection.execute(text(
                    "SELECT COUNT(*) FROM ("
                    " SELECT provider, sport, entity_type, external_id "
                    " FROM external_identities "
                    " GROUP BY provider, sport, entity_type, external_id "
                    " HAVING COUNT(*) > 1"
                    ") AS duplicate_groups"
                )).scalar_one()
                report["duplicate_provider_identities"] = int(duplicate_groups)

            if report["missing_expected_tables"]:
                report["warnings"].append(
                    "One or more expected tables are absent; check migration state before ingestion."
                )
            if not report["alembic_revisions"]:
                report["warnings"].append(
                    "No Alembic revision was recorded; do not infer schema currency from table presence."
                )
            if report["duplicate_provider_identities"]:
                report["errors"].append("Duplicate provider-scoped external identities were found.")

            if engine.dialect.name == "sqlite":
                connection.rollback()
    except SQLAlchemyError as exc:
        report["connection"] = "failed"
        report["errors"].append(f"{type(exc).__name__}: {exc}")

    report["certification"] = (
        "review_required" if report["errors"] or report["missing_expected_tables"]
        else "observations_only"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a read-only database inventory; does not migrate or mutate data."
    )
    parser.add_argument(
        "--output", type=Path,
        help="Optional JSON report destination. Parent directories are created if needed.",
    )
    args = parser.parse_args()

    report = certify()
    rendered = json.dumps(report, indent=2, default=str)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")

    return 2 if report["connection"] != "ok" or report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
