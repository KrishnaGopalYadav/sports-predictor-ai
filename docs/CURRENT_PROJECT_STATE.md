# Current project state — 14 December 2026

## Audit scope and confidence

This is a remote GitHub audit of the public repository at the time of writing. It does not claim access to the owner's Mac, Docker daemon, local PostgreSQL volume, Railway database, or uncommitted Codex workspace. Database revision, row counts, backup integrity, local startup and local working-tree state therefore remain **unverified** and must be checked in the owner's environment before any migration is applied.

Repository: `KrishnaGopalYadav/sports-predictor-ai`
Default branch: `main`
Audited main SHA: `c3c37b98439f8e535b8f8261d0f265187328e7ef`
Visibility: public
Audit date: 2026-12-14

## Current repository state

The main branch contains a multi-sport FastAPI/PostgreSQL/Alembic backend, a Next.js frontend, Docker Compose development stack, a worker, cricket and football ingestion modules, model/evaluation APIs, account/security features, a source-attributed research pipeline, and web/mobile/desktop scaffolding.

The README explicitly positions the product as a private research/validation system, not a public prediction service. A 2–3 month real-world validation period and measured accuracy/calibration are release gates.

## Pull request state

- PR #29, rights-aware multi-sport research crawler: merged 2026-12-13. Adds approved RSS/Atom source registry, controlled crawling, excerpt-only storage, source metadata and migration `0015_research_source_catalog`.
- PR #28, global sports platform design/scale plan: merged 2026-12-13.
- PR #27, Alembic metadata/model monitoring fix: still **open and draft** at audit time. Head `0c146041b4e35e766220a8e33d93df3c6d862639`; base main. Compare reports 8 commits ahead and 2 behind, status diverged. Do not merge without reconciling the two main commits and validating the result.
- PRs #24–#26 are merged and include accounts/RBAC, admin env forwarding and browser auth/security hardening.

PR #27 changes seven files: `backend/app/main.py`, `backend/app/sports/model_registry.py`, `backend/app/sports/monitoring_models.py`, `backend/app/user_models.py`, `backend/migrations/env.py`, `backend/requirements-dev.txt`, and `docker-compose.yml`. The diff adds model-registry imports to Alembic metadata, moves the monitoring ORM mapping into the model-registry module, adds login-attempt indexes, removes startup `Base.metadata.create_all`, and adds an API startup migration command. These changes are directionally sensible but require fresh-database, upgrade, startup and PostgreSQL metadata checks. PR #27's own description says local `alembic check`, backend tests and startup validation are pending.

## Branch inventory

The remote branch search returned:
- `main`
- `docs/billion-scale-hld-lld-plan`
- `feature/accounts-rbac-saved-matches`
- `feature/calibrated-model-training`
- `feature/completed-scorecard-ingestion`
- `feature/contextual-team-form-v2`
- `feature/evidence-v3-inference-guard`
- `feature/fixture-history-reconciliation`
- `feature/fixtures-live-rag-foundation`
- `feature/historical-data-coverage`
- `feature/live-evaluation-feedback`
- `feature/live-prior-adjustment`
- `feature/model-evidence-ui`
- `feature/model-monitoring-rollback`
- `feature/multi-platform-release`
- `feature/multi-sport-foundation`
- `feature/multi-user-auth`
- `feature/multisport-data-ml-apis`
- `feature/phase-1-5-cricsheet-ingestion`
- `feature/rights-aware-rag-crawler`
- `feature/shrunk-player-forecasts`
- `feature/sportmonks-live-ingestion`
- `feature/sportmonks-provider-adapter`
- `feature/stages-1-8-end-to-end`
- `feature/verified-evidence-features`
- `fix/admin-email-env-forwarding`
- `fix/alembic-model-monitoring-metadata`
- `fix/production-release-gates`
- `security/account-hardening`
- `security/account-hardening-batch1`

Only PR #27 was compared in detail during this initial pass. The remaining branch list is an inventory, **not** a claim that each branch contains unique unmerged work. Each branch still needs a main comparison and PR/commit ownership check before cleanup or cherry-picking.

## CI evidence

Latest visible main runs at SHA `c3c37b98439f8e535b8f8261d0f265187328e7ef`:
- Backend tests: completed, success.
- End-to-end simulation: completed, success.

This is CI evidence for that commit; it does not prove the owner's local database is migrated, populated or healthy, nor that real provider credentials/data are configured. Earlier cancelled workflow attempts are not treated as failures of the latest main SHA.

## Migration and metadata findings

The main branch contains migration files through:
- `0014_account_security`
- `0015_research_source_catalog`

The migration graph includes two `0011` revisions (live prediction evaluations and model monitoring) joined by `0012_merge_live_eval_monitoring`. Migration `0015_research_source_catalog` descends from `0014_account_security`.

Main's `backend/migrations/env.py` imports core, sport, learning, feature, backtest, evidence, platform and user models, but does **not** import `app.sports.model_registry`. Main's `backend/app/main.py` does import `model_registry`, and `backend/app/sports/monitoring_models.py` separately declares `ModelMonitoringSnapshot`. This is consistent with the specific metadata gap described by PR #27: Alembic may not see `model_versions` and model monitoring metadata when running autogenerate/check. The ORM definitions and migration DDL must be reconciled with PR #27 on a disposable PostgreSQL database.

Main's `backend/app/main.py` still calls `Base.metadata.create_all(bind=engine)` at application startup. This is an unsafe schema-management fallback and can mask missing migrations. PR #27 removes it, but the API startup command then needs a robust, tested migration-first startup path and the worker must not race schema initialization.

Migration `0015` adds columns and indexes to `research_documents`, creates `research_document_entities` and `research_sources`. Its upgrade assumes `research_documents` already exists. Verify this on a fresh database and from the supported prior revision before deployment. No database has been modified during this audit.

## Data and provider coverage

The existing documentation states:
- Cricket: Cricsheet Test/ODI/T20 JSON backfill and structured innings/batting/bowling/delivery persistence are available; source coverage is not all world cricket, and source correction reconciliation and complete player career histories remain gaps.
- Football: StatsBomb Open Data import supports selected competitions/seasons from a local checkout/export; it is not a comprehensive fixture or live-data provider.
- Sportmonks/provider-normalized sync seams exist, but actual coverage depends on credentials, entitlements, configured competitions and adapter mapping.
- Research: PR #29 supplies an approved-feed crawler foundation; it is not an unrestricted crawler or complete global source inventory.
- In-play forecast code is explicitly documented as experimental heuristic output, not trained/calibrated production probabilities.
- The existing model trainer is a small chronological team-form baseline; broader calibration, segment evaluation, player models and sufficient prospective data remain necessary.

No current database counts, fixture coverage totals, source freshness, real provider sync success or prediction metrics were available from the remote repository audit.

## Immediate implementation sequence

1. Preserve the populated database. Obtain a verified backup and inspect the actual local and staging Alembic revisions read-only.
2. Reconcile PR #27 with main, inspect migration/model/index differences and run `alembic check`, fresh-schema and upgrade tests against disposable PostgreSQL databases.
3. Remove implicit startup table creation only with migration-first startup and worker ordering proven by tests.
4. Produce a full branch reconciliation matrix, then selectively retain or close branches based on unique work and current PR state.
5. Measure cricket/football source coverage, duplicate/rejected records, competition/season/gender/format coverage and fixture freshness from actual database/provider data.
6. Validate leakage-safe features and pre-match baselines using chronological holdouts; publish log loss, Brier score and calibration by sport/competition/format.
7. Complete provider-backed live ingestion and safe stale-feed behavior; do not substitute synthetic scores.
8. Complete RAG citations/freshness evaluation and user-facing workflows using real records.
9. Run backup/restore, security, frontend, end-to-end and private prospective validation gates before release.

## Explicit non-claims

This audit does not certify the local or Railway database, does not claim all branches have been reconciled, does not certify real-world source coverage, does not claim trained/calibrated prediction quality, and does not approve public deployment.
