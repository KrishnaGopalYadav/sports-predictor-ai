# Current project state — 14 December 2026

## Audit scope and confidence

This is a remote GitHub audit. It does not claim access to the owner's Mac, Docker daemon, local PostgreSQL volume, Railway database, or uncommitted Codex workspace. Actual database revision, row counts, backup integrity, local startup and local working-tree state remain **unverified**. Do not apply migrations to a populated database until its backup and actual revision have been verified.

Repository: `KrishnaGopalYadav/sports-predictor-ai`
Default branch: `main`
Audited main SHA: `c3c37b98439f8e535b8f8261d0f265187328e7ef`
Audit date: 2026-12-14

## Current repository state

Main contains a multi-sport FastAPI/PostgreSQL/Alembic backend, Next.js frontend, Docker Compose stack, background worker, cricket and football ingestion modules, model/evaluation APIs, account/security features, research pipeline and web/mobile/desktop scaffolding.

The README positions the product as a private research/validation system, not a public prediction service. A 2–3 month real-world validation period and measured accuracy/calibration are release gates.

## Pull requests

- PR #29 — rights-aware multi-sport research crawler: merged 2026-12-13. Adds approved RSS/Atom source registry, controlled crawling, excerpt-only storage, source metadata and migration `0015_research_source_catalog`.
- PR #28 — global sports platform design/scale plan: merged 2026-12-13.
- PR #27 — Alembic metadata/model monitoring fix: open and draft at audit time. Its branch has now been reconciled with latest main (details below); do not merge until the new CI run and review complete.
- PR #30 — this audit document: open. Backend tests and end-to-end simulation passed for its current head at the time of this update.
- PRs #24–#26 are merged and include accounts/RBAC, admin env forwarding and browser auth/security hardening.

## PR #27 — reconciliation and remaining validation

Original branch head: `0c146041b4e35e766220a8e33d93df3c6d862639`.
Original merge base: `7fb7b95edfef09709c2ff99db127e86cbe8d9830`.
It was 8 commits ahead and 2 behind main.

The two main-only commits changed README, platform release routes/models, worker, research crawler, migration 0015 and documentation. None of those paths overlapped PR #27's seven changed files. I constructed a merge commit preserving the full main tree and applying the seven PR branch file blobs, with both histories as parents. The branch update used an expected-head check (no force push).

New reconciled head: `f79ddc1c902bb7af3abf3ee4f2182236db40a91a`.
Compare now reports 9 commits ahead, 0 behind, with the original seven-file PR diff retained. The PR is still open/draft. GitHub Actions for the new reconciled head had not yet appeared at the time of the check.

PR #27 changes:
- Imports `model_registry` in Alembic's metadata environment.
- Declares `ModelMonitoringSnapshot` with the model registry metadata rather than a duplicate ORM table declaration.
- Adds ORM indexes matching the login-attempt indexes already present in migration 0014.
- Removes startup `Base.metadata.create_all()`.
- Runs `alembic upgrade head` before API startup in Compose and makes worker startup wait for healthy API.

These changes address real issues, but require successful CI on the reconciled head, an explicit `alembic check`, fresh database and prior-revision upgrade validation. The worker dependency ordering and API migration-first behavior also need a startup test.

## Branch reconciliation inventory

The following is a remote branch comparison against current main. Ahead/behind counts are Git commit graph counts, not proof of unique useful product work. PR ownership and each branch's unique diff still need review before cherry-picking or deleting.

| Branch | Ahead | Behind | Status |
|---|---:|---:|---|
| docs/billion-scale-hld-lld-plan | 13 | 2 | Diverged |
| feature/accounts-rbac-saved-matches | 35 | 9 | Diverged |
| feature/calibrated-model-training | 8 | 19 | Diverged |
| feature/completed-scorecard-ingestion | 13 | 20 | Diverged |
| feature/contextual-team-form-v2 | 7 | 18 | Diverged |
| feature/evidence-v3-inference-guard | 4 | 13 | Diverged |
| feature/fixture-history-reconciliation | 13 | 12 | Diverged |
| feature/fixtures-live-rag-foundation | 24 | 24 | Diverged |
| feature/historical-data-coverage | 7 | 23 | Diverged |
| feature/live-evaluation-feedback | 16 | 10 | Diverged |
| feature/live-prior-adjustment | 8 | 11 | Diverged |
| feature/model-evidence-ui | 5 | 14 | Diverged |
| feature/model-monitoring-rollback | 14 | 15 | Diverged |
| feature/multi-platform-release | 49 | 26 | Diverged |
| feature/multi-sport-foundation | 1 | 80 | Diverged |
| feature/multi-user-auth | 28 | 13 | Diverged |
| feature/multisport-data-ml-apis | 0 | 74 | Behind |
| feature/phase-1-5-cricsheet-ingestion | 0 | 102 | Behind |
| feature/rights-aware-rag-crawler | 1 | 1 | Diverged |
| feature/shrunk-player-forecasts | 5 | 17 | Diverged |
| feature/sportmonks-live-ingestion | 14 | 21 | Diverged |
| feature/sportmonks-provider-adapter | 11 | 22 | Diverged |
| feature/stages-1-8-end-to-end | 24 | 71 | Diverged |
| feature/verified-evidence-features | 40 | 16 | Diverged |
| fix/admin-email-env-forwarding | 1 | 8 | Diverged |
| fix/alembic-model-monitoring-metadata | 9 | 0 | Ahead |
| fix/production-release-gates | 3 | 25 | Diverged |
| security/account-hardening | 0 | 7 | Behind |
| security/account-hardening-batch1 | 0 | 3 | Behind |

The branches already behind main with no unique commits in the comparison are candidates for archival only after confirming their PRs are merged/closed and no uncommitted local work depends on them. Diverged branches require selective diff inspection; never bulk-merge them.

## CI evidence

Latest main runs at `c3c37b98439f8e535b8f8261d0f265187328e7ef`:
- Backend tests: completed, success.
- End-to-end simulation: completed, success.

The PR #27 original head had backend and end-to-end workflow runs reported successful. Its reconciled merge head is awaiting new workflow results.

PR #30's current head had backend tests and end-to-end simulation completed successfully. CI is evidence for tested commits only; it does not certify the owner's local/staging database, real provider coverage or prediction quality.

The end-to-end workflow runs `alembic history`, `alembic upgrade head`, starts the API against disposable PostgreSQL, runs backend tests, smoke-tests baseline prediction/evaluation APIs, builds the frontend, validates Compose and checks platform configuration. It does **not** currently run `alembic check`.

## Migration and metadata findings

Main contains migrations through:
- `0014_account_security`
- `0015_research_source_catalog`

The migration graph includes two `0011` revisions (live prediction evaluations and model monitoring) joined by `0012_merge_live_eval_monitoring`. Migration `0015_research_source_catalog` descends from `0014_account_security`.

Main's `backend/migrations/env.py` did not import `app.sports.model_registry`, while the application did. `backend/app/sports/monitoring_models.py` separately declared `ModelMonitoringSnapshot`. This is the metadata issue addressed by PR #27.

Main's `backend/app/main.py` still invoked `Base.metadata.create_all(bind=engine)` at startup. PR #27 removes this fallback and adds migration-first Compose startup. Validate the combined changes before merge.

Migration `0015` adds columns/indexes to `research_documents`, creates `research_document_entities` and `research_sources`. Its upgrade assumes `research_documents` already exists. Test this on a fresh database and from the supported prior revision. No database was modified during this audit.

## Data and provider coverage

Existing project documentation states:
- Cricket: Cricsheet Test/ODI/T20 JSON backfill and structured innings/batting/bowling/delivery persistence are available. Coverage is not all world cricket; correction reconciliation and complete player career histories remain gaps.
- Football: StatsBomb Open Data import supports selected competitions/seasons from a local checkout/export; it is not a comprehensive fixture or live-data provider.
- Sportmonks/provider-normalized sync seams exist, but actual coverage depends on credentials, entitlements, configured competitions and adapter mapping.
- Research: PR #29 provides an approved-feed crawler foundation, not an unrestricted crawler or complete global source inventory.
- In-play forecast code is documented as experimental heuristic output, not trained/calibrated production probabilities.
- The existing model trainer is a small chronological team-form baseline; broader calibration, segment evaluation, player models and sufficient prospective data remain necessary.

No live database counts, fixture coverage totals, source freshness, real provider sync success or prediction metrics were available from the remote repository audit.

## Immediate next steps

1. Wait for PR #27 CI on the reconciled head; add explicit `alembic check` to the disposable PostgreSQL validation and review any metadata diffs.
2. Verify a backup and inspect actual local/staging Alembic revisions read-only. Do not run migration against populated DB until revision and backup are verified.
3. Validate fresh DB, supported previous revision to head, API startup, worker startup and model metadata on disposable PostgreSQL.
4. Review unique changes on diverged branches and map each to merged/open PRs; retain only still-useful work.
5. Measure cricket/football source coverage, duplicate/rejected records, competition/season/gender/format coverage and fixture freshness from actual provider/database data.
6. Validate leakage-safe features and pre-match baselines using chronological holdouts; report log loss, Brier score and calibration by sport/competition/format.
7. Complete provider-backed live ingestion and safe stale-feed behavior; never substitute synthetic scores.
8. Complete RAG citation/freshness evaluation and user-facing workflows using real records.
9. Run backup/restore, security, frontend, end-to-end and private prospective validation before release.

## Explicit non-claims

This audit does not certify the local or Railway database, claim all divergent branches contain unique unmerged features, certify real-world source coverage, claim trained/calibrated prediction quality, or approve public deployment.
