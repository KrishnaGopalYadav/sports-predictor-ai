# Current project state — 14 December 2026

## Audit scope and confidence

This is a remote GitHub audit. It does not claim access to the owner's Mac, Docker daemon, local PostgreSQL volume, Railway database, or uncommitted Codex workspace. Actual database revision, row counts, backup integrity, local startup and local working-tree state remain **unverified**. Do not apply migrations to a populated database until its backup and actual revision have been verified.

Repository: `KrishnaGopalYadav/sports-predictor-ai`
Default branch: `main`
Audited main SHA: `2dc05138644a93aafb3e82fa3ae6dc6864dac3e3`
Audit date: 2026-12-14

## Current repository state

Main contains a multi-sport FastAPI/PostgreSQL/Alembic backend, Next.js frontend, Docker Compose stack, background worker, cricket and football ingestion modules, model/evaluation APIs, account/security features, research pipeline and web/mobile/desktop scaffolding.

The README positions the product as a private research/validation system, not a public prediction service. A 2–3 month real-world validation period and measured accuracy/calibration are release gates.

## Pull requests

- PR #29 — rights-aware multi-sport research crawler: merged 2026-12-13. Adds approved RSS/Atom source registry, controlled crawling, excerpt-only storage, source metadata and migration `0015_research_source_catalog`.
- PR #28 — global sports platform design/scale plan: merged 2026-12-13.
- PR #27 — Alembic metadata/model monitoring fix: merged 2026-12-14 after fresh PostgreSQL, `alembic check`, previous-revision upgrade, API startup, backend and end-to-end validation.
- PR #30 — current project state audit: merged 2026-12-14.
- PR #31 — admin data coverage diagnostics API and Operations UI: merged 2026-12-14 after backend tests and end-to-end simulation.
- PR #32 — consolidated Cricsheet all-match ingestion and normalized cricket metadata: merged 2026-12-14 after 103 backend tests and PostgreSQL end-to-end validation.
- PRs #24–#29 are also merged; #29 provides the rights-aware research crawler.
- PRs #24–#26 are merged and include accounts/RBAC, admin env forwarding and browser auth/security hardening.

## PR #27 — completed

PR #27 was reconciled with main using a non-force merge commit and an expected-head update, then validated and squash-merged. Its changes:
- Import model-registry metadata into Alembic.
- Register model-monitoring ORM metadata consistently.
- Align login-attempt indexes.
- Remove implicit `Base.metadata.create_all()` from API startup.
- Run `alembic upgrade head` before API startup in Compose and make worker startup wait for API health.

The PR's end-to-end workflow now runs both `alembic upgrade head` and `alembic check` on a fresh PostgreSQL database, plus a separate upgrade from revision `0014_account_security` to head. Both metadata checks passed. The user's populated local/staging database was not touched.

## Branch reconciliation inventory

The following is the initial remote branch comparison against the pre-PR31/32 main baseline. Ahead/behind counts are Git commit graph counts, not proof of unique useful product work; several feature branches were squash-merged and therefore retain old commit ancestry. The branches `feature/data-coverage-diagnostics` and `feature/cricsheet-all-match-archive` have since been merged through PRs #31 and #32. Do not cherry-pick their historical branches.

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

PR #32 head `af44aedfa54c4bca450195640ac04ea7bfe209ec` passed 103 backend tests and the complete end-to-end simulation, including migration to `0016`, `alembic check`, upgrade from `0014`, API startup, backend/ingestion tests, prediction/evaluation smoke tests, frontend production build, Compose and platform configuration. The merge commit on main is `2dc05138644a93aafb3e82fa3ae6dc6864dac3e3`; its post-merge CI was still running at the time of this update.

The deployment workflow `web-deploy.yml` was triggered by the main push but its deploy job was **skipped** because `ENABLE_PRODUCTION_DEPLOY` is not set to `true`. No production deployment was performed. Deployment remains explicitly deferred.

CI evidence is commit-specific; it does not certify the owner's local/staging database, actual full-archive ingestion, real provider coverage or prediction quality.

The end-to-end workflow now runs `alembic history`, `alembic upgrade head`, `alembic check`, a separate upgrade from `0014_account_security` to head, API startup against disposable PostgreSQL, backend/ingestion tests, prediction/evaluation smoke tests, frontend production build, Compose and platform configuration validation.

## Migration and metadata findings

Main contains migrations through:
- `0014_account_security`
- `0015_research_source_catalog`
- `0016_cricket_match_metadata`

The migration graph includes two `0011` revisions (live prediction evaluations and model monitoring) joined by `0012_merge_live_eval_monitoring`. Migration `0015_research_source_catalog` descends from `0014_account_security`.

PR #27 fixed the metadata gap: Alembic imports the model registry and the monitoring model is registered consistently. API startup no longer invokes `Base.metadata.create_all()`; Compose runs migrations before serving requests and worker startup waits for API health.

Migration `0015` adds research-source catalog structures. Migration `0016_cricket_match_metadata` adds nullable match format, gender, team type, balls-per-over, scheduled overs and match end date fields, plus a super-over flag on cricket innings and supporting indexes. The migration is tested on a fresh PostgreSQL database and from revision `0014_account_security` through head, with `alembic check` passing after both paths. No populated user database was modified.

## Data and provider coverage

Current repository state:
- Cricket: PR #32 replaces the three-archive T20/ODI/Test backfill with Cricsheet's consolidated `all_json.zip` adapter. It normalizes `TEST`, `ODI`, `T20`, `IT20`, `ODM`, `MDM`, source-provided gender/team type, balls-per-over, scheduled overs, source-provided season and multi-day end date. It preserves multi-innings/super-over metadata, accepts valid no-delivery/no-result matches, stores player registry identities and reconciles previously imported records idempotently. The archive is licensed ODC-BY 1.0 and does not represent all world cricket; Cricsheet documents withheld/unavailable matches.
- Cricket coverage: the admin-only `GET /api/v1/data/coverage` reports persisted match/scorecard/format/gender coverage. The Operations UI displays those counts. This is database coverage, not source-wide completeness.
- Football: StatsBomb Open Data import supports selected competitions/seasons from a local checkout/export; it is not a comprehensive fixture or live-data provider.
- Sportmonks/provider-normalized sync seams exist, but actual coverage depends on credentials, entitlements, configured competitions and adapter mapping.
- Research: PR #29 provides an approved-feed crawler foundation, not an unrestricted crawler or complete global source inventory.
- In-play forecast code remains experimental heuristic output, not trained/calibrated production probabilities. The existing trainer remains a small chronological team-form baseline; broader calibration, segment evaluation, player models and sufficient prospective data remain necessary.

PR #32's synthetic archive fixture validates the consolidated ZIP pipeline; the 151 MB published archive has **not** been downloaded or ingested into the owner's populated database in this session. No live database counts, fixture coverage totals, source freshness, real provider sync success or prediction metrics are currently certified.

## Immediate next steps

1. Verify a backup and inspect the actual local PostgreSQL revision/data read-only. The connected Railway workspace did not expose a configured Sports Predictor service/database. Do not migrate the user's populated database until backup and revision are verified.
2. Download the official Cricsheet all-match archive in a controlled local/staging environment, run the new ingestion in dry-run/manifest mode, review rejected records and license attribution, then load only after backup verification.
3. Measure actual cricket/football database coverage, source identities, competition/season/gender/format coverage, structured-scorecard gaps and fixture freshness.
4. Expand football historical source coverage beyond selected StatsBomb Open Data competitions and validate provider licensing/entitlements.
5. Use normalized format/gender/team-type fields in time-aware cricket feature pipelines and evaluate format-specific baselines.
6. Validate leakage-safe cricket/football baselines with chronological holdouts; report log loss, Brier score and calibration by sport/competition/format.
7. Complete provider-backed fixture/live ingestion and safe stale-feed behavior; no real provider feed has been certified in this audit.
8. Complete RAG citation/freshness evaluation and user-facing workflows using real records.
9. Run backup/restore, security, frontend, end-to-end and private prospective validation before release.

## Explicit non-claims

This audit does not certify the local database, actual ingestion of the consolidated Cricsheet archive, real-world provider coverage, trained/calibrated prediction quality, or public deployment. The production deployment workflow remained gated and its deploy job was skipped.
