# Historical data coverage and backfill

## Cricket: Cricsheet

The consolidated all-match importer is run from backend with:

    python -m app.ingestion.cricsheet_backfill
    python -m app.ingestion.cricsheet_backfill --load-db

It downloads the published `all_json.zip` archive, reads ZIP members without extracting paths, writes normalized JSONL and an auditable coverage manifest. It normalizes source-provided Test/ODI/T20/IT20/ODM/MDM format, gender, team type, balls per over, scheduled overs, season, multi-day end date and player registry IDs. It preserves multi-innings/super-over metadata and retains valid no-delivery/no-result matches.

At the 14 December 2026 audit, [Cricsheet's official download page](https://cricsheet.org/downloads/) listed 23,604 published matches: 4,806 women's and 18,798 men's. The page also disclosed 388 withheld matches. These are a dated source-catalogue snapshot, not a promise that every match in world cricket is available; re-check the live page and the downloaded archive manifest on each backfill.

Reimports reconcile existing match metadata, player identities, scorecard rows and delivery events without duplicating records. The adapter does not delete existing rows. The manifest reports format/gender/team-type/competition/season breakdowns, validation issues, deliveries, matches without deliveries and created vs reconciled records.

Cricsheet JSON match data is published under ODC-BY 1.0. Preserve attribution and the applicable licence with derived datasets. Cricsheet notes that some matches are withheld and that the archive represents its published coverage, not all world cricket. Re-run the backfill periodically to pick up newly published/corrected source records. Reconciliation updates known records, but operators must still review source corrections and data-quality manifests before treating a refreshed archive as canonical truth.

The admin-only `GET /api/v1/data/coverage` endpoint reports persisted cricket matches, entities, structured innings/batting/bowling/delivery coverage and format/gender/team-type breakdowns. It reports database coverage, not source-wide completeness.

For football, the same endpoint reports completed-match event coverage, expected-goals coverage and player-stat coverage separately, including matches with no event records. A completed match with no event file can have a verified score and match-stat row while its xG/player/event data remains unknown. The Operations UI exposes these percentages so a match-stat row cannot be mistaken for a complete event feed.

## Football: StatsBomb Open Data

The StatsBomb importer accepts a local checkout/export root containing `data/matches` and `data/events`; it intentionally does not download the repository or imply commercial-feed rights. It validates match IDs, dates and final scores, retains valid completed match results even when event files are absent, and leaves unavailable event/player statistics null rather than fabricating them.

Its manifest reports matches seen/normalized/loaded, missing event files, matches with/without events, event and player-stat counts, competition/season/competition-season/team coverage and date range. It records the upstream repository URL and a reminder to follow current source licence and attribution terms. This is the open-data coverage available in the selected upstream checkout, not a comprehensive football fixture or live-data provider.

## Quality gates

For every backfill, retain the manifest and review files seen vs normalized matches, invalid counts and reasons, new loads vs duplicates, delivery/event counts, source URL, retrieval timestamp and licence/attribution metadata.

A high normalized count is not a completeness guarantee. Measure coverage by competition, season, match format, gender and team against an explicit source catalogue. Do not train production-grade models until missingness and source corrections are quantified.

The repository implementation and synthetic archive fixtures have passed CI, but the full published Cricsheet archive and a full StatsBomb Open Data checkout have not yet been ingested into the owner's populated database. Actual database coverage must be measured after a verified backup and controlled load.
