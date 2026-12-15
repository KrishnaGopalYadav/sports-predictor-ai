# Database certification (read-only)

Use this before any historical-data backfill. The report observes the database selected by the backend's `DATABASE_URL`; it does not run Alembic, create tables, change rows, or contact a provider.

## 1. Confirm which database is selected

From the repository root, inspect the configured environment locally. Do not paste connection strings, passwords, tokens, or full environment files into issues or chat.

For Docker Compose, the API container uses the Compose PostgreSQL service. For Railway, run the command only in the intended Railway service/environment and confirm its database variable is attached to the correct environment before execution.

## 2. Run the read-only inventory

Local Docker Compose:

```sh
docker compose exec api python -m scripts.certify_database
```

If the script is not importable as a package in the current image, run it directly:

```sh
docker compose exec api sh -c 'PYTHONPATH=/app python /app/scripts/certify_database.py'
```

Save a report inside the mounted data directory:

```sh
docker compose exec api python scripts/certify_database.py \
  --output /app/data/reports/database-certification.json
```

The report contains:
- Database dialect and connection outcome (never the connection string).
- All observed Alembic revision values.
- Missing expected schema tables.
- Row counts for core match, event, identity and sport-specific tables.
- Match counts grouped by sport and status.
- Provider-scoped external identity counts and duplicate-key groups.

The script sets a read-only transaction on PostgreSQL. On SQLite it enables query-only mode. It does not claim source completeness or backup validity.

## 3. Interpret the result

- `connection = ok`: the configured database was reachable for this read-only inspection.
- `missing_expected_tables` non-empty: stop; inspect migration history and environment selection before ingestion.
- Empty `alembic_revisions`: stop; schema presence alone does not prove that migrations are current.
- Non-zero `duplicate_provider_identities`: stop and investigate before importing more data.
- `certification = observations_only`: inventory completed, but this is not a full production sign-off.

The tool intentionally does not compare against a hard-coded latest Alembic head. Check the repository's migration graph and deployed revision together; multiple revision rows can be legitimate only when the migration graph explicitly defines a merge.

## 4. Backup and restore gate (operator procedure)

Before any command with `--load-db`:
1. Identify the exact target environment and database.
2. Take a fresh PostgreSQL custom-format backup using the approved credential path; do not put passwords in shell history.
3. Verify the backup file is non-empty and record its checksum and timestamp.
4. Restore the backup into a separate disposable database and run `pg_restore --list` plus application-level smoke checks against that restored copy.
5. Save the read-only certification report from the target before ingestion.
6. Run ingestion first without `--load-db`; inspect the source manifest and validation issues.
7. Only after review, schedule a controlled single-worker load. Do not run concurrent importers for the same provider.
8. Run certification again and compare before/after counts and source manifests.

A successful `pg_dump` alone does not prove recoverability. Never test restore by overwriting the only working database.

## 5. Data source-specific gates

### Cricsheet

First download/normalize without database writes:

```sh
docker compose exec api python -m app.ingestion.cricsheet_backfill
```

Review `/app/data/cricsheet/backfill_manifest.json` and its counts, coverage, validation issues, retrieval time and licence note. Then inspect the generated normalized data. Only a reviewed manifest may proceed to a separately approved `--load-db` run.

### StatsBomb Open Data

Use a local checkout/export with `data/matches` and `data/events`:

```sh
docker compose exec api python -m app.ingestion.statsbomb \
  --source /app/data/raw/statsbomb
```

Review `/app/data/processed/statsbomb/manifest.json`, especially matches seen/normalized, missing events, event counts, player-stat counts, competition/season coverage and invalid records. This is the selected open-data checkout's coverage, not complete world-football coverage.

Do not use `--load-db` until source licensing/attribution, manifest quality and backup/restore gates have been reviewed.
