# Historical data coverage and backfill

## Cricket: Cricsheet

The one-archive importer remains available. The expanded all-format backfill is run from backend with:

    python -m app.ingestion.cricsheet_backfill
    python -m app.ingestion.cricsheet_backfill --load-db

The backfill downloads the published Test, ODI and T20 JSON archives, validates each match, writes normalized JSONL and per-format manifests, and produces backfill_manifest.json. ZIP members are parsed in-memory, not extracted to disk. Database persistence is idempotent through the existing Cricsheet provider identity and external match ID.

The importer stores match format in the raw source payload and creates structured innings, batting, bowling and delivery records. It does not yet claim complete historical player career statistics or complete coverage of all cricket competitions.

Cricsheet JSON match data is published under ODC-BY 1.0; XML data is CC BY 4.0. Preserve attribution and the applicable licence with derived datasets. Cricsheet notes that some matches are withheld and that the archive represents its published coverage, not all world cricket. Re-run the backfill periodically to pick up newly published/corrected source records. The current importer skips already-known identities, so source correction reconciliation remains a follow-up before treating a refreshed archive as canonical truth.

## Football: StatsBomb Open Data

The existing StatsBomb importer accepts a local checkout/export root. It intentionally does not silently download or imply commercial redistribution rights. Use the upstream open-data repository, retain source match IDs and attribution, and verify current terms before publishing derived work. This is research coverage for selected competitions/seasons, not a comprehensive football fixture or live-data provider.

## Quality gates

For every backfill, retain the manifest and review files seen vs normalized matches, invalid counts and reasons, new loads vs duplicates, delivery/event counts, source URL, retrieval timestamp and licence/attribution metadata.

A high normalized count is not a completeness guarantee. Measure coverage by competition, season, match format, gender and team against an explicit source catalogue. Do not train production-grade models until missingness and source corrections are quantified.
