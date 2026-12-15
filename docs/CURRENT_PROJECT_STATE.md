# Current project state — 14 December 2026

## Audit scope and confidence

This is a remote GitHub audit. It does not claim access to the owner's Mac, Docker daemon, local PostgreSQL volume, Railway database, or uncommitted Codex workspace. Actual database revision, row counts, backup integrity, local startup and local working-tree state remain **unverified**. Do not apply migrations to a populated database until its backup and actual revision have been verified.

Repository: `KrishnaGopalYadav/sports-predictor-ai`
Default branch: `main`
Audited main SHA: `a2030adf089f1344d6ea2505d75db51e157edb4f`
Audit date: 2026-12-15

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
- PR #33 — refresh current state, backlog and implementation plan: merged 2026-12-14.
- PR #34 — format-aware cricket feature set v4: merged 2026-12-14 after 105 backend tests and PostgreSQL end-to-end validation.
- PR #35 — StatsBomb missing-event handling and coverage manifests: merged 2026-12-14 after 106 backend tests and PostgreSQL end-to-end validation.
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

The following is the initial remote branch comparison against the pre-PR31/32 main baseline. Ahead/behind counts are Git commit graph counts, not proof of unique useful product work; several feature branches were squash-merged and therefore retain old commit ancestry. The branches `feature/data-coverage-diagnostics`, `feature/cricsheet-all-match-archive`, `feature/format-aware-cricket-features` and `feature/statsbomb-coverage-manifest` have since been merged through PRs #31, #32, #34 and #35. Do not cherry-pick their historical branches.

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

PR #32 head `af44aedfa54c4bca450195640ac04ea7bfe209ec` passed 103 backend tests and the complete end-to-end simulation, including migration to `0016`, `alembic check`, upgrade from `0014`, API startup, backend/ingestion tests, prediction/evaluation smoke tests, frontend production build, Compose and platform configuration.

PR #34 head `ea7be09c81942adadc1dee1f7b784d6a52036522` passed 105 backend tests and the complete end-to-end simulation. PR #35 head `c09d6c9beb133ea98c3c3b6d30f6be23da3120cf` passed 106 backend tests and the complete end-to-end simulation, including fresh/prior-revision PostgreSQL migration checks, API startup, prediction/evaluation smoke tests, frontend build, Compose and platform configuration. The current main merge commit is `48acf272f0153e74be0a27174f4d6a2fc73b9701`; post-merge CI is commit-specific.

The deployment workflow `web-deploy.yml` was triggered by the main push but its deploy job was **skipped** because `ENABLE_PRODUCTION_DEPLOY` is not set to `true`. No production deployment was performed. Deployment remains explicitly deferred.

CI evidence does not certify the owner's local/staging database, actual full-archive ingestion, real provider coverage or prediction quality.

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
- Cricket: PR #32 provides a consolidated Cricsheet `all_json.zip` adapter. It normalizes `TEST`, `ODI`, `T20`, `IT20`, `ODM`, `MDM`, source-provided gender/team type, balls-per-over, scheduled overs, season and multi-day end date. It preserves multi-innings/super-over metadata, accepts valid no-delivery/no-result matches, stores player registry identities and reconciles previously imported records idempotently. The official download page currently lists 23,604 matches (4,806 women's and 18,798 men's) and says 388 matches are withheld; archive coverage changes and does not represent all world cricket. Source: https://cricsheet.org/downloads/.
- Cricket coverage: the admin-only `GET /api/v1/data/coverage` reports persisted match/scorecard/format/gender/team-type coverage. The Operations UI displays those counts. This is database coverage, not source-wide completeness.
- Cricket feature engineering: PR #34 advances the default candidate feature contract to `team-form-v4` (58 dimensions). It scopes known cricket history by format, gender, team type and balls-per-over. v1/v2/v3 vector contracts remain available for existing champions. v4 is not proof of predictive improvement; chronological backtesting and calibration remain required.
- Football: PR #35 improves the StatsBomb Open Data local-checkout importer. It retains verified final scores when event files are missing, does not fabricate player/event statistics, rejects missing final scores and reports coverage by competition, season, teams, date range and event completeness. It still depends on a permitted local StatsBomb Open Data checkout and is not a comprehensive fixture or live-data provider.
- Sportmonks/provider-normalized sync seams exist, but actual coverage depends on credentials, entitlements, configured competitions and adapter mapping.
- Research: PR #29 provides an approved-feed crawler foundation, not an unrestricted crawler or complete global source inventory.
- In-play forecast code remains experimental heuristic output, not trained/calibrated production probabilities. Model design/evaluation policies now exist, but real chronological backtests, calibration, segment evaluation and prospective validation remain incomplete.

PR #32's synthetic archive fixtures and PR #35's synthetic StatsBomb directory fixtures validate the ingestion code paths. The full Cricsheet archive and a full StatsBomb Open Data checkout have **not** been loaded into the owner's populated database in this session. No live database counts, fixture coverage totals, source freshness, real provider sync success or prediction metrics are currently certified.

## Immediate next steps

1. Verify a backup and inspect the actual local PostgreSQL revision/data read-only. The connected Railway workspace did not expose a configured Sports Predictor service/database. Do not migrate the user's populated database until backup and revision are verified.
2. Download the official Cricsheet all-match archive in a controlled local/staging environment, run the new ingestion in manifest mode, review rejected records and licence attribution, then load only after backup verification.
3. Ingest a permitted full StatsBomb Open Data checkout and compare the source manifest with persisted football match/player-stat coverage.
4. Measure actual cricket/football database coverage, source identities, competition/season/gender/format coverage, structured-scorecard gaps and fixture freshness.
5. Train v4 candidates on verified cricket records, compare them with existing champions and simple baselines, and report log loss, Brier score and calibration by sport/competition/format/gender.
6. Validate football baselines with chronological holdouts and extend source coverage where permitted.
7. Complete provider-backed fixture/live ingestion and safe stale-feed behavior; no real provider feed has been certified in this audit.
8. Complete RAG citation/freshness evaluation and user-facing workflows using real records.
9. Run backup/restore, security, frontend, end-to-end and private prospective validation before release.

## Explicit non-claims

This audit does not certify the local database, actual ingestion of the consolidated Cricsheet archive or full StatsBomb Open Data checkout, real-world provider coverage, trained/calibrated prediction quality, or public deployment. The production deployment workflow remained gated and its deploy job was skipped.


## Repository continuation update — 15 December 2026

- Latest main commit at this audit: `a2030adf089f1344d6ea2505d75db51e157edb4f`.
- PR #27 is closed and merged (2026-12-14). Its original PR description listed local validation as pending, but the subsequent repository audit records that disposable-PostgreSQL CI validated fresh migration, `alembic check`, upgrade from `0014_account_security`, API startup and end-to-end checks. The owner's local and Railway databases remain unverified.
- PR #37 (football event and xG coverage diagnostics) was reviewed against its seven-file patch and merged by squash on 2026-12-15 as `a2030adf089f1344d6ea2505d75db51e157edb4f`.
- PR #37 CI passed backend unit tests, PostgreSQL integration, migration-chain validation, `alembic check`, prior-revision upgrade, API startup, prediction/evaluation smoke tests, frontend production build, Docker Compose and platform configuration checks.
- The post-merge main workflows are running as of this audit. Production deploy was skipped by the existing `ENABLE_PRODUCTION_DEPLOY` gate; no deployment was initiated.
- The current feature branch inventory includes many historical branches whose commits remain divergent because work was squash-merged. Compare file-level diffs and PR history before treating commit graph counts as unmerged work. Branches associated with merged PRs #27 and #31–#37 must not be cherry-picked wholesale.
- Latest repository tree contains migrations `0000` through `0016`, including the explicit merge revision `0012_merge_live_eval_monitoring`. Alembic environment imports app models, sport models, feature/backtest/evidence/platform models, model registry and user models.
- No direct access was available to the owner's Mac, local Docker volumes, local PostgreSQL, Railway database or uncommitted Codex workspace. Actual DB revision, row counts, backup/restore integrity, full Cricsheet archive ingestion and full StatsBomb checkout ingestion remain unverified.
