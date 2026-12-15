# Product Completion Backlog and Acceptance Criteria

This document is the implementation source of truth for the private research product. Domain registration, public hosting, production deployment and store publication are explicitly deferred until the local product is complete and has passed the private validation period.

## Current implementation status (audited against main)

| Capability | Current state | Completion requirement |
|---|---|---|
| Cricket historical acquisition | Consolidated Cricsheet all-match ZIP adapter; normalized Test/ODI/T20/IT20/ODM/MDM, gender/team type, multi-day dates, super-overs, no-delivery matches, player registry identities and idempotent reconciliation | Run the 23,604-match published archive against a verified database backup; review 388 withheld matches and prove actual database coverage |
| Football historical acquisition | StatsBomb local-checkout adapter persists results even when event files are missing; manifest reports competition/season/team/date and event completeness | Ingest a permitted full StatsBomb Open Data checkout; verify source and DB coverage; expand only with licensed sources |
| Data coverage diagnostics | Admin-only `GET /api/v1/data/coverage` plus Operations UI for cricket/football counts, structured scorecard coverage, metadata breakdown and provider provenance; both ingestion pipelines emit source coverage manifests | Run against actual populated database; add source-catalogue coverage and provider freshness checks |
| Database/migration reliability | Alembic metadata registered; migration-first startup; migrations through `0016`; CI checks fresh PostgreSQL and upgrade from `0014` with `alembic check` | Verify real local/staging database revision, backup/restore and safe rollout before applying migrations |
| Match calendar | Match table and provider historical imports exist; calendar API lists persisted records | Automated future fixture discovery/sync, competition filters, freshness monitoring and complete calendar UI |
| Live match ingestion | Generic MatchEvent storage and live status enum exist | Provider adapters, polling/webhooks, idempotent event ingestion, reconciliation, live-state projections |
| In-play predictions | No verified live prediction engine | Sport-specific state-aware models, probability snapshots after material events, calibration and latency monitoring |
| RAG | Document ingestion/chunking, optional Ollama embeddings, lexical fallback, cited as-of retrieval/answers, and admin-approved RSS/Atom excerpt crawling exist | Source inventory and rights review by market/sport/tournament, licensed search/provider connectors, canonical entity resolution, scaled vector/lexical index, retrieval/citation/freshness/abstention evaluation |
| Feature engineering | `team-form-v4` default candidate contract (58 dimensions) scopes cricket history by format, gender, team type and balls-per-over; v1/v2/v3 remain replayable | Rebuild snapshots from verified complete data, compare v4 against existing champions and baselines, then validate by sport/format/gender/competition |
| Match prediction | Elo/Poisson baselines and model lifecycle primitives exist; v4 feature contract is implemented but not performance-certified | Trained, sport-specific models, leakage-safe walk-forward validation and calibration |
| Player prediction | Poisson proxy exists | Historical player feature pipeline, role/lineup/minutes uncertainty and trained forecasts |
| Learning | Post-match scoring and offline governance primitives exist | Automated ingestion/evaluation/training, champion/challenger execution, approval/promotion and rollback |
| Research agent | Admin-governed feed registration and crawl jobs plus manual claim review exist | Broader approved source discovery, source ranking, multilingual extraction, structured claim verification/expiry, provider/entity reconciliation and coverage monitoring |
| Background jobs | Not a complete production worker system | Scheduler, queue, retries, idempotency, dead-letter handling and operational visibility |
| Product UI | Single-page research dashboard with admin Operations data-coverage diagnostics | Separate pages for fixtures, match centre, live centre, player profiles, RAG/research, model lab and complete data health |
| Notifications | Software update metadata only | Match alerts, lineup changes, live probability movement and post-match reports |
| Platform support | Web/PWA/Capacitor/Tauri scaffolding | Native builds, device QA, signed updater validation and accessibility |
| Reliability/security | Auth/RBAC foundations, PostgreSQL migrations, migration-first startup, CI and Docker validation | Rate limits, full observability, verified backups/restore drills, operational runbooks and security tests |

## Verified implementation batch — 14 December 2026

- PR #27 merged: Alembic metadata consistency, removal of implicit table creation, migration-first Compose startup and worker ordering. CI validates `alembic upgrade head` plus `alembic check` on fresh PostgreSQL and a separate upgrade from `0014_account_security`.
- PR #31 merged: admin-only persisted data coverage endpoint and Operations UI.
- PR #32 merged: consolidated Cricsheet all-match archive adapter, migration `0016`, normalized cricket metadata, player registry IDs, super-over and no-delivery handling, idempotent reconciliation and source-attributed coverage manifests.
- PR #32 passed 103 backend tests and PostgreSQL end-to-end validation for migration to `0016`, fresh/prior-revision upgrades, API startup, ingestion tests, prediction/evaluation smoke tests and frontend build.
- PR #33 refreshed project state, backlog and implementation plan.
- PR #34 added `team-form-v4` (58 dimensions), format/gender/team-type/balls-per-over scoped cricket history and v1/v2/v3 champion compatibility; 105 backend tests and end-to-end validation passed.
- PR #35 retained StatsBomb result-only matches, rejected missing final scores and added competition/season/team/date/event-coverage manifests; 106 backend tests and end-to-end validation passed.
- Both historical ingestion pipelines are tested with synthetic fixtures. The published Cricsheet archive and full StatsBomb Open Data checkout have not yet been ingested into the owner's populated database; actual source/database coverage remains unverified.
- Production deployment remains deferred. The production website workflow is gated by `ENABLE_PRODUCTION_DEPLOY`; its deploy job was skipped.

## Required architecture

### 1. Fixture discovery and calendar

- Provider-specific fixture adapters must normalize to a common fixture contract.
- Persist provider identity, source timestamps, scheduled time with timezone, competition/season, venue and participant identities.
- Sync incrementally, idempotently and with provider-specific rate limits.
- Reconcile postponements, venue changes, team changes, cancellations and duplicate fixtures.
- Provide paginated filters by sport, date range, competition, team and status.
- Display source freshness and distinguish "no fixtures" from "provider unavailable".
- Never synthesize fixtures to fill gaps.

### 2. Live match state and in-play forecasts

- Ingest score/clock/period/innings/overs, wickets/cards, substitutions, lineups and event timeline from licensed/authorized providers.
- Persist raw provider payloads and normalized immutable events with provider event IDs and event timestamps.
- Build a versioned materialized live-state projection per match.
- Handle out-of-order events, duplicate delivery, corrections, abandoned/resumed matches and provider outages.
- Recompute in-play forecasts on material events and/or bounded intervals; save every forecast with model version, state version, observed-at timestamp and feature snapshot.
- Cricket state must include innings, score, wickets, overs/balls, target, required rate, batting/bowling side and match format.
- Football state must include score, match clock, period, red/yellow cards, substitutions, lineups and available event statistics.
- In-play model output must be calibrated and validated separately from pre-match output. If live state is stale or incomplete, suppress probability or label it stale; do not fabricate certainty.

### 3. RAG and research

- Ingest official competition/team/player sources and permitted news feeds with source URL, publisher, published-at, fetched-at, language, rights/retention metadata and content hash.
- Extract clean text, chunk it with document lineage, and store embeddings plus lexical indexes.
- Retrieval must combine semantic and lexical matching, metadata filters, source credibility and strict as-of-time filtering.
- Every generated summary or feature suggestion must carry supporting source citations and quoted evidence spans.
- Conflicting claims remain unresolved until corroborated; expired claims must not be used.
- RAG provides contextual evidence, not a replacement for structured statistics or the prediction model.
- Keep pre-match retrieval cutoff at prediction time; live retrieval cutoff at the live forecast time.
- Evaluate retrieval recall, citation correctness, freshness, hallucination rate and abstention behaviour.

### 4. Learning and future-match impact

- Freeze pre-match predictions and their feature/evidence snapshots.
- Evaluate only after verified final outcomes and player performance data arrive.
- Live events update the current match-state model, not the historical result table.
- After completion, verified final stats enter the historical training corpus only after validation.
- Future matches may use the newly completed match as historical evidence only when its final result was available before the future prediction's as-of cutoff.
- Train candidates on chronological windows; test on strictly later fixtures; compare against a frozen champion on identical fixtures.
- Promotion requires sufficient sample size, calibration and subgroup checks, no leakage, no material regression and an auditable approval/rollback record.
- Keep separate pre-match and in-play model families and metrics.

## Completion gates

1. **Data gate:** source coverage, freshness, entity resolution and reconciliation meet documented thresholds for both sports.
2. **Prediction gate:** walk-forward out-of-sample log loss/Brier score and calibration are reported by competition, season and context; no accuracy claim without evidence.
3. **Live gate:** event ingestion is idempotent, state remains consistent under replay/out-of-order events, forecasts are timestamped and stale feeds trigger safe abstention.
4. **RAG gate:** citations resolve to retained source content; as-of tests prevent future-information leakage; retrieval evaluation is repeatable.
5. **Learning gate:** frozen/challenger evaluation, promotion and rollback are automated and audited.
6. **Product gate:** every user workflow is available through a dedicated responsive page and real API integration.
7. **Platform gate:** build, install, core workflow, offline/error state and update checks pass on web, Android, iPhone, iPad, macOS and Windows.
8. **Reliability gate:** restore drill, monitoring, security checks and full end-to-end regression pass.
9. **Private validation gate:** run local real-world predictions for 2–3 months and publish a transparent performance report before any public release decision.

## Delivery policy

- Keep `main` as the stable integration branch.
- Implement in dependency-ordered, reviewable PRs; test before merge.
- Keep all production deployment gates disabled.
- Do not configure a public domain or publish binaries during implementation.
- Do not claim live, RAG, ML, or accuracy capabilities until the corresponding completion gate passes.

# 10. Billion-account and high-load readiness plan

A billion registered accounts is a long-term design goal, not a current capacity claim or a reason to overbuild before private validation. Product must define DAU/MAU, peak concurrency, peak read/write/event QPS, hot-match fanout, geography, retention, latency and availability targets before capacity estimates or vendor commitments. Real-time accuracy depends on provider publication, coverage and correction SLAs as well as our pipeline; infrastructure alone cannot guarantee it.

| Phase | Priority and owner | Work and exit evidence |
|---|---|---|
| 0. Scope and baseline | P0; product, data, platform | Approve user/traffic scenarios, sports/competitions, provider contracts/licensing, freshness definitions, initial SLOs and launch scope. Capture deployment topology and DB/data counts. Produce threat model and cost envelope. |
| 1. Private trustworthy vertical slice | P0; data, ML | Select one initial competition per sport and approved sources. Run idempotent ingest, reconciliation and correction handling; record raw manifests, provenance and as-of snapshots. Establish baseline models, proper scoring/calibration, stale-data suppression and frozen prediction ledger. |
| 2. 2–3 month prospective validation | P0; product, data, ML | Operate privately through the observation period. Track coverage/freshness, late/corrected events, pre-match/live metrics, player outcomes, calibration by segment, failures and fixed-versus-adaptive comparison. Publish an internal evidence report; no public accuracy claim without it. |
| 3. Production-like single-region pilot | P1; platform, security | Add managed deployment, workload identity/secrets, auth/rate limits, observability/on-call, backups/restore drills, migration safety, provider circuit breakers, durable event handoff and runbooks. Validate recovery/moderate load before a bounded private cohort. |
| 4. Multi-cell/global read path | P1; platform, client | Separate ingestion/API/inference/fanout pools; add read projections, CDN/cache rules, regional routing, bounded SSE/WebSocket fanout and client snapshot/reconnect semantics. Run hot-match load/soak/spike tests at an approved workload. |
| 5. Multi-region/billion-account capacity | P2; platform, SRE, security | Add cell ownership/fencing, replicated logs, partitioned storage, regional failover, residency/deletion controls, abuse protection, cost governance and tested disaster recovery. Demonstrate SLO/cost at registered-user and peak-concurrency scenarios independently. |
| 6. Public-release decision | Gate; product, legal, security, data | Pass data, model, live, privacy/security, licensing, reliability, platform and validation gates; review incident/rollback readiness and performance report. Public deployment stays disabled until this decision. |

## 10.1 Immediate pending work from the project side

1. Confirm whether “billion users” means registered accounts, monthly active users or a specific peak-concurrency target; approve a workload model.
2. Select the first production-intended cricket/football competitions and confirm licensed-provider coverage, event latency, correction semantics, rate limits, retention and redistribution rights.
3. Supply/configure owner-held provider credentials and local feed endpoints; capture real manifests and source-to-database reconciliation evidence.
4. Finish the local Alembic metadata check noted in the current draft PR; review/merge that metadata fix through normal PR process before schema evolution.
5. Implement the trustworthy event path: durable receipt, inbox/outbox, correction/replay, versioned projection, stale/conflict abstention and frozen pre-match/live snapshots.
6. Establish the prediction ledger/dashboard for log loss, Brier/RPS, calibration, coverage, freshness, player outcomes and fixed-versus-adaptive evaluation.
7. Complete the private 2–3 month observation; record results and failure modes.
8. Complete security/privacy review, backup/restore, observability/on-call, incident/rollback runbooks, platform QA and sports-data/legal review.
9. Define and run realistic capacity tests; evolve to regional cells only after measured bottlenecks require them.

## 10.2 Decisions to keep open until evidence exists

Keep cloud, broker, cache, database-sharding, inference-runtime and region choices replaceable until provider contracts, query patterns, target workload and cost tests are known. Preserve seams now: versioned contracts, idempotent handlers, immutable events, partition keys, read/write separation, model/data lineage and explicit stale states. Do not move the private research system to a complex multi-region stack before validation establishes product value and traffic shape.

## 10.3 Release gate

High-load architecture does not relax the existing private validation gate. No public prediction service or accuracy claim should be approved until the 2–3 month real-world observation report, data coverage/freshness evidence, calibrated time-aware results, model governance, provider licensing, security/reliability review and rollback evidence are complete. Billion-account readiness requires separate measured capacity/failover evidence.

# 11. Product benchmark, differentiators and design follow-up

The HLD includes a dated representative market scan of global live-score apps, cricket specialists, data vendors and prediction-led products. The intended product scope adopts proven category expectations—multi-sport/tournament discovery, live score/timeline and stats, player/team profiles, alerts, explainable probability forecasts, score/player projections, tournament projections, forecast history and accuracy reporting—subject to provider rights and validation.

Proposed differentiators are: immutable forecast audit ledger; provenance/freshness/conflict view; scenario studio; replayable match/forecast timeline; playing-time-aware player distributions; tournament path simulator; personalized multi-sport analyst; calibrated model council; coverage-quality map; and supported counterfactual impact analysis. These are proposals and require user research, data licensing, model feasibility and staged validation.

## 11.1 Work required to turn the design into product

1. Agree registered-user, DAU/MAU and peak-concurrency goals separately; provide launch/10x/target traffic assumptions and hot-event profile.
2. Approve product audience and any betting/fantasy/market-data boundary. Decide which benchmark features are core, later, licensed/paid, or explicitly excluded.
3. Inventory existing APIs/UI/data against the capability set; distinguish implemented, partially implemented, simulated and absent. Do not promote a scaffold as operational.
4. Select source/provider coverage by sport and tournament; verify latency, correction, historical depth, player stats, lineups, licenses and redistribution terms.
5. Implement sport/competition catalog, coverage status and provider/entity mappings; complete target-specific sport modules.
6. Implement event/agent trust pipeline, explicit stale/conflict abstention, prediction ledgers, team/player/time-horizon outputs and tournament simulations as separately testable increments.
7. Build user journeys for discovery, live centre, player/team profile, forecast/explanation, history/accuracy lab and research assistant; add personalization, localization and accessibility.
8. Validate each feature against sample users and real feeds; benchmark output quality, freshness, latency, cost and load before expanding sport/competition scope.
9. Load-test to approved workload bands and execute failure/recovery exercises. Revisit vendor and multi-region decisions only when measurements justify them.
10. Complete private 2–3 month validation and the public-release gate already listed above.

The market scan is a point-in-time snapshot checked 2026-12-13 and should be refreshed before product launch. Competitor feature descriptions are based on public pages and may change or be limited by region, competition, rights, or subscription.


## Market benchmark and product feature decisions

See [`COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md`](COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md) for a representative scan across 28+ countries/markets, citations, the consolidated feature catalog and brainstormed differentiators. Convert the catalog into implementation issues only after product prioritizes each capability and data/legal owners confirm source rights. The immediate private-validation scope remains narrow: reliable source coverage, event correction/replay, calibrated prediction ledger and the 2–3 month prospective observation. Product-wide score apps, user personalization, richer player forecasts, multi-sport expansion, media and scale work are subsequent phases with explicit gates.


## Verified implementation update — 15 December 2026

- PR #37 merged as `a2030adf089f1344d6ea2505d75db51e157edb4f`. The football coverage API and Operations UI now report completed-match event, xG and player-stat coverage separately, including completed matches with no event records.
- StatsBomb normalization distinguishes an absent event file (`xG = null`) from a present event feed with no shots (`xG = 0.0`). This prevents missing data from being represented as a measured zero.
- PR #37 CI passed backend unit tests, PostgreSQL integration, migration checks, `alembic check`, upgrade from the previous supported revision, API startup, prediction/evaluation smoke tests, frontend production build, Compose and platform configuration validation.
- Main's post-merge workflows are running; production deployment remains skipped by the explicit deployment gate.
- Actual full Cricsheet archive ingestion and full StatsBomb Open Data ingestion into the owner's database are still not proven. The next acquisition milestone is to verify backup/restore, inspect the real database revision, run source ingestion with coverage manifests, and compare source-wide versus persisted coverage.
