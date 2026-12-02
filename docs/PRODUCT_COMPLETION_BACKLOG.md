# Product Completion Backlog and Acceptance Criteria

This document is the implementation source of truth for the private research product. Domain registration, public hosting, production deployment and store publication are explicitly deferred until the local product is complete and has passed the private validation period.

## Current implementation status (audited against main)

| Capability | Current state | Completion requirement |
|---|---|---|
| Match calendar | Match table and provider historical imports exist; calendar API now lists persisted records | Automated future fixture discovery/sync, competition filters, coverage/freshness monitoring, UI calendar |
| Live match ingestion | Generic MatchEvent storage and live status enum exist | Provider adapters, polling/webhooks, idempotent event ingestion, reconciliation, live-state projections |
| In-play predictions | No verified live prediction engine | Sport-specific state-aware models, probability snapshots after material events, calibration and latency monitoring |
| RAG | Evidence records with review, conflict detection and as-of filtering exist | Document/news corpus, chunking, embeddings/index, hybrid retrieval, grounded context assembly, citations and evaluation |
| Match prediction | Elo/Poisson baselines exist | Trained, sport-specific models, leakage-safe walk-forward validation and calibration |
| Player prediction | Poisson proxy exists | Historical player feature pipeline, role/lineup/minutes uncertainty and trained forecasts |
| Learning | Post-match scoring and offline governance primitives exist | Automated ingestion/evaluation/training, champion/challenger execution, approval/promotion and rollback |
| Research agent | Manual evidence submission and verification exist | Automated source discovery, source ranking, extraction, claim verification and expiry |
| Background jobs | Not a complete production worker system | Scheduler, queue, retries, idempotency, dead-letter handling and operational visibility |
| Product UI | Single-page research dashboard | Separate pages for fixtures, match centre, live centre, player profiles, RAG/research, model lab and data health |
| Notifications | Software update metadata only | Match alerts, lineup changes, live probability movement and post-match reports |
| Platform support | Web/PWA/Capacitor/Tauri scaffolding | Native builds, device QA, signed updater validation and accessibility |
| Reliability/security | Basic CI, Docker, PostgreSQL and migrations | Auth/authorization, rate limits, secrets, observability, backups, restore drills and security tests |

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
