# Historical data ingestion and time-aware features

## Cricsheet all-match JSON

The adapter downloads or reads Cricsheet's consolidated `all_json.zip` archive. It reads ZIP members without extracting untrusted archive paths, validates source metadata, and writes normalized JSONL plus an auditable manifest. The normalized fields include match format (`Test`, `ODI`, `T20`, `IT20`, `ODM`, `MDM`), gender, team type, balls per over, scheduled overs, start/end dates, competition and source-provided season. Missing source metadata remains null rather than being guessed.

When `--load-db` is enabled, the adapter persists match metadata, teams, competition/season, venues, player rosters, player registry identities, multi-innings scorecards, batting/bowling performances, delivery events, super-over flags and observed player-team affiliations. Matches with no deliveries (for example, a no-result/abandoned fixture) are retained as match records and counted separately instead of being discarded. Reingestion uses provider-scoped match and player identities to avoid duplicate rows.

The archive includes the matches Cricsheet currently publishes, not all cricket played worldwide. Cricsheet documents withheld/unavailable matches, and archive contents change over time. The data is provided under the Open Data Commons Attribution licence; preserve the required attribution and review licence terms before redistributing derived datasets. See https://cricsheet.org/downloads/ and https://cricsheet.org/licensing/.

```bash
cd backend
# Download and normalize the consolidated archive; persist records only when explicitly requested
python -m app.ingestion.cricsheet --download --output /app/data/processed/cricsheet
python -m app.ingestion.cricsheet --download --output /app/data/processed/cricsheet --load-db

# Or use the orchestrated backfill and consolidated coverage manifest
python -m app.ingestion.cricsheet_backfill --output /app/data/cricsheet --load-db
```

The manifest reports files seen, normalized/loaded/reconciled/invalid counts, deliveries, matches without deliveries, validation issues, and breakdowns by match format, gender, team type, competition and season. The admin-only `GET /api/v1/data/coverage` endpoint reports persisted database coverage and structured-scorecard coverage; it does not claim source completeness.

## StatsBomb Open Data

The StatsBomb adapter accepts a local Open Data checkout with `data/matches` and `data/events`. It validates match IDs, dates and final scores; normalizes competition/season coverage, player event aggregates, expected goals and raw event payloads; and writes a manifest with match counts, event completeness, teams, competitions, seasons and date range.

A valid completed match is retained even when its event JSON file is absent. The result and goals are persisted in `FootballMatchStat`, while missing player/event statistics remain absent rather than being fabricated. The manifest separately counts missing event files and matches without events. Missing final scores are rejected instead of silently converted to 0–0.

With `--load-db`, it persists match, team, competition, venue, player, match-event, football match-stat and football player-match-stat records. Provider-scoped external identities make repeat imports idempotent. The manifest records the official StatsBomb Open Data repository URL and reminds operators to follow its current licence and attribution terms.

```bash
cd backend
python -m app.ingestion.statsbomb --source /path/to/StatsBomb --output /app/data/processed/statsbomb
python -m app.ingestion.statsbomb --source /path/to/StatsBomb --output /app/data/processed/statsbomb --load-db
```

This adapter does not download the repository, imply rights to non-public StatsBomb feeds or provide live data. The admin data-coverage endpoint reports persisted football match and player-stat counts; the ingestion manifest provides the local source-checkout coverage breakdown.

## Time-aware feature snapshots

Feature set `team-form-v1` is generated for a target match at its scheduled time. The query only includes completed matches whose `scheduled_at` is strictly earlier than the target. The target match and future matches cannot contribute to the snapshot.

The current feature set includes, per team:

- matches used, wins, draws, losses and win rate;
- chronological recent-form sequence;
- days since the most recent prior match;
- average goals for/against (football) or runs for/against (cricket), when structured score rows exist.

Each persisted snapshot records its feature-set version, target `as_of`, source match IDs and latest source cutoff. Regenerating the same match/version updates the existing snapshot rather than duplicating it.

```bash
# Create or refresh the feature snapshot for match 123
curl -X POST "http://localhost:8000/api/v1/features/snapshot/123?lookback=5"

# Retrieve the saved snapshot
curl "http://localhost:8000/api/v1/features/snapshot/123"
```


## Evidence provenance and review

Evidence is stored separately from historical match outcomes. Each record captures its source, optional source URL and external ID, publication time, observation time, expiry, confidence, subject and value. New records remain `pending`; contradictory values for the same match/subject/evidence type observed within 24 hours are quarantined as `conflicted`. Only manually reviewed `verified` evidence is returned to a prediction-time query.

```bash
curl -X POST http://localhost:8000/api/v1/evidence \
  -H "Content-Type: application/json" \
  -d '{"match_id":123,"evidence_type":"player_availability","subject_type":"player","subject_key":"player-42","value":{"available":true},"source_name":"official-club-report","observed_at":"2026-12-01T09:00:00Z","published_at":"2026-12-01T08:00:00Z","confidence":0.95}'

# Review an evidence record after checking its source
curl -X POST http://localhost:8000/api/v1/evidence/1/verify

# Only verified evidence known at the requested prediction time is returned
curl "http://localhost:8000/api/v1/matches/123/evidence?as_of=2026-12-02T12:00:00Z"
```

This is the provider-neutral evidence/provenance layer. No live injury, lineup, weather or score provider is connected yet; a provider adapter and licensing/API credentials are still required.

## Walk-forward Elo backtesting

The current backtest replays completed fixtures in kickoff order. Each prediction is generated from ratings learned only from earlier kickoff times; all fixtures at the same kickoff time are predicted before any of their results update ratings. Per-match probabilities, pre-match ratings, final ratings, Log Loss and Brier score are persisted.

```bash
curl -X POST http://localhost:8000/api/v1/backtests/elo \
  -H "Content-Type: application/json" \
  -d '{"sport":"football","k_factor":20,"home_advantage":55}'
curl http://localhost:8000/api/v1/backtests/1
```

This is a chronological Elo replay baseline, not a trained machine-learning model. Feature-based model training, calibration and champion promotion remain separate gates.

## Real post-match evaluation

After a match is marked completed and its pre-match prediction rows have been persisted, evaluate the frozen probabilities:

```bash
curl -X POST http://localhost:8000/api/v1/matches/123/evaluate
```

The endpoint maps the actual result to the sport's outcome classes, calculates Log Loss and Brier score for each unevaluated prediction, stores the metrics without changing the original probabilities, and records a `dataset_kind=real` learning event. Synthetic lifecycle simulations remain separately labelled and are never included in this real-data evaluation path.

This records outcome feedback; it does not automatically retrain or promote a model. Retraining and promotion remain governed by separate sample-size, leakage, calibration and champion/challenger checks.

# 7. High-load realtime data path (target LLD)

This extends the current importer/API design. It is a migration path; the current application does not yet implement the event bus, regional cells, read projections, WebSocket fanout or billion-user capacity described here.

## 7.1 Record contract and temporal semantics

Provider adapters should emit a versioned envelope before sport-specific normalization:

~~~json
{
  "schema_version": 1,
  "sport": "football",
  "provider": "provider-name",
  "competition_id": "provider-scoped-id",
  "match_id": "internal-id",
  "external_match_id": "provider-id",
  "external_event_id": "provider-event-id",
  "revision": 1,
  "event_type": "score_update",
  "event_time": "2026-12-13T12:00:00Z",
  "published_at": "2026-12-13T12:00:01Z",
  "received_at": "2026-12-13T12:00:02Z",
  "provider_sequence": 184,
  "payload_hash": "sha256:...",
  "raw_payload_ref": "object://...",
  "payload": {}
}
~~~

event_time is not interchangeable with published_at or received_at. Preserve nullable source timestamps as nullable; do not synthesize them. Use UTC instants plus the competition's original timezone where needed. Every derived state/prediction stores state_version, as_of cutoff, source_event_ids, feature_set_version, model_version, generated_at and freshness status.

APIs return source/state timestamps and a status such as fresh, delayed, stale, conflicted or unavailable. Thresholds are sport/competition/provider-specific, configurable and observable; stale or conflicted live state suppresses probability or marks it unusable.

## 7.2 Ingestion path and delivery semantics

1. **Adapter:** authenticate to an approved provider; handle pagination, cursors, quotas, retries and schema changes. Isolate providers and sports into separate workers/quotas.
2. **Durable receipt:** validate envelope size/schema and persist raw payload durably before acknowledging receipt. Store content hash and provider cursor/sequence.
3. **Inbox/deduplication:** enforce idempotency on (provider, sport, external_match_id, external_event_id, revision). If stable IDs are absent, use a documented derived key and retain collision evidence. Consumers are at-least-once; achieve exactly-once effects through idempotent writes rather than assuming broker semantics.
4. **Event log:** publish normalized immutable events to a durable partitioned log keyed by sport|competition|internal_match_id. Preserve per-match order within a partition; do not require global order.
5. **Validation/order:** validate legal transitions and identities; buffer bounded out-of-order events, track watermarks/lateness, and quarantine malformed or contradictory facts. Corrections create a new revision/tombstone linked to the superseded event.
6. **Projection:** update a versioned match-state projection with a monotonic partition sequence. Retain older events for audit, but do not let them roll back current state.
7. **Prediction:** trigger the sport-specific live model on material changes or bounded cadence. Persist exact input state version and model artifact; never block score ingestion on slow inference.
8. **Fanout:** publish compact versioned updates to regional gateways. Clients recover gaps through a snapshot read.
9. **Reconciliation:** periodically compare local fixtures/results/cursors with provider snapshots; surface corrections and unresolved mismatches for review.

Use an inbox/outbox or equivalent transactional handoff around database-to-log publication, and replay from the immutable log after projection bugs/schema upgrades. Dead-letter events retain source references and failure reasons; replay is operator-controlled and idempotent.

## 7.3 Storage layout and partition strategy

Keep distinct logical stores even if the first deployment uses PostgreSQL for several:
- **Raw archive:** encrypted object storage, partitioned by provider/sport/date, with immutable payloads and manifests.
- **Operational registry:** accounts, provider identities, fixture metadata, model registry and governance in relational storage.
- **Event log:** append-only normalized events, partitioned by sport and match key.
- **Current-state projection:** compact per-match snapshot plus event sequence/version, optimized for reads.
- **Prediction history:** append-only snapshots partitioned by sport/date, indexed by match and generated time.
- **Analytical/training store:** curated, licensed, versioned data with feature lineage and as-of joins, isolated from online serving.

Keep PostgreSQL transactions/migrations at current scale. At scale, shard high-write event tables by stable match partition and time, and account tables separately. Avoid a single hot league, match, cache key or global counter. Benchmark partition choices against retention, correction/replay and query patterns before migration.

## 7.4 Read and subscription APIs

Use distinct contracts:
- GET /matches/{id}/state: authoritative snapshot with state_version, event sequence, source timestamps and freshness.
- GET /matches/{id}/predictions/latest: latest forecast with probability vector, model/feature versions, input state version, generated time and status.
- GET /matches/{id}/events?after={sequence}: bounded recovery/replay window subject to authorization and retention.
- GET /matches/{id}/stream (SSE) or WebSocket: subscribe after a snapshot sequence; include heartbeats and bounded queues.

On connection, the client fetches a snapshot then subscribes from its sequence. Server detects expired cursors/gaps and requests a resnapshot. Messages are versioned/deduplicated. Coalesce replaceable snapshots for slow clients; do not drop durable audit events. Apply per-account/IP connection and message quotas. Keep read APIs/fanout separate from ingestion/model workers.

## 7.5 Cache and freshness rules

Cache stable/public responses by default. A cache key includes sport, match, locale/representation and entitlement scope. Personalized payloads are private. Live snapshots carry event/state version and a freshness deadline; update from projection events and use a short TTL as a safety net. On miss/staleness, read the authoritative projection. If that is unavailable, return degraded status rather than stale data presented as current.

Use request coalescing for hot fixtures, bounded TTL jitter and regional cache protection to avoid stampedes. Do not use unbounded fanout buffers or cache invalidation as the only correctness mechanism.

## 7.6 Prediction snapshot and evaluation invariants

- Freeze pre-match probabilities and feature/evidence snapshot at prediction time.
- Bind every live forecast to one exact match-state version and cutoff.
- Keep event-time and knowledge-time joins separate to prevent future-information leakage.
- A correction may create a corrected current projection and separately recorded forecast; never rewrite what was originally known/shown.
- Evaluate only against verified final outcomes, retaining outcome source/revision.
- Track calibration/proper scoring separately for pre-match/live, sport, competition, model version and freshness bucket.
- Candidate training consumes curated offline snapshots, never mutable online cache state. Champion changes remain gated and auditable.

## 7.7 Failure behavior and operations

Provider timeout, quota exhaustion, invalid schema, event gap, conflicting result, stale feed, log lag, projection lag, inference overload and fanout saturation are distinct conditions. Apply bounded retries with jitter, circuit breakers and provider-specific backpressure. Continue durable event processing when inference is degraded; mark forecasts stale/unavailable and recover asynchronously. Never fabricate events, silently switch providers or infer “no match” from provider failure.

Dashboards/alerts cover provider lag/coverage; dedupe/correction/quarantine; consumer lag; projection age; stale/suppressed forecasts; inference latency/errors; stream reconnects/gap recovery; cache hit/miss; DB saturation; and cost by sport/region/provider. Define runbooks and retention/replay procedures before production.

## 7.8 Acceptance tests before scale claims

Require provider contract/correction tests; idempotency/order/replay properties; as-of leakage tests; chaos tests for provider, broker, database and region failures; realistic hot-match load/soak/spike tests; and measured recovery/cost. CI simulations do not replace provider-integrated tests or the 2–3 month prospective validation. Approve the load envelope and SLOs before interpreting a pass/fail result.

# 8. Product capabilities, sport/competition model and agent interfaces

## 8.1 Catalog and domain contracts

Create a catalog for Sports, Competitions, Seasons, Stages and Formats. Each competition configuration carries: sport ID; governing rule-set/version; provider mappings and source entitlements; timezone; season/stage dates; roster/lineup rules; event schema version; supported targets; data coverage/freshness status; model versions; and localization metadata.

The shared envelope carries IDs, timestamps, provenance, competition and schema version. The sport plugin owns event semantics and validates transitions. Competition-specific rules are configuration where possible; true rule differences remain versioned code. A provider ID is never treated as globally unique: resolve by provider + sport + competition/entity type + external ID. Keep alias/history tables for name changes, transfers and provider remaps.

A new tournament can be onboarded without new prediction code only when its sport's normalized schema/rules fit and licensed coverage is adequate. A new sport requires its own event contract, parser, state machine, feature tests, target definitions, baseline and evaluation report.

## 8.2 Agent task API and trust boundary

Every agent job is a bounded, replayable task with:
- job ID, sport/competition/match/entity IDs and task type;
- requested as-of cutoff and deadline;
- allowed source/tools and data classification;
- input snapshot/version and prompt/tool/model version;
- structured output schema, citations/evidence spans and confidence;
- validation result, cost/token budget, retry state and trace ID.

Return states are completed, partial, rejected, timed_out or unavailable. Persist agent proposals separately from verified sports facts. The validator checks entity resolution, timestamps, source allowlist, rights, schema and conflicts. A material fact becomes model-eligible only when the deterministic policy says verified; otherwise lower confidence, quarantine or abstain. Agent tasks cannot write match score/result tables, feature values, prediction probabilities or model registry status directly.

## 8.3 Agent and model workflow by time

| Trigger/horizon | Work | Published result |
|---|---|---|
| T-24h / fixture created | Fixture/coverage check; research agents collect permitted form, injury and context evidence; deterministic feature snapshot | Preliminary team and player distributions, uncertainty and source list |
| T-60m / lineup window | Refresh provider facts; extract predicted/confirmed lineup separately; resolver handles conflicts | Versioned forecast reflecting lineup confidence and player participation probability |
| Match start | Freeze pre-match forecast and exact as-of snapshot | Immutable pre-match record for evaluation |
| Material live event / bounded interval | Ingest, dedupe and project event; run fast sport-specific state model; optional retrieval only when new evidence matters | Updated live win probability, remaining score/goal distributions and selected player distributions with state version |
| Final result | Verify official/authorized scorecard; score all saved predictions; classify data/model error | Settled forecast ledger, metrics and error record |
| Scheduled offline cycle | Historical analyst suggests diagnostics; deterministic feature/training pipeline builds challenger; independent evaluation | Candidate report, never automatic unreviewed weights |
| Tournament round/result | Update fixture/results and run reproducible Monte Carlo scenarios | Table/qualification/title probabilities with simulation version and data cutoff |

The language model may explain a feature or cite an evidence item, but team/player numeric distributions come from sport-specific statistical/ML models. Agent consensus is not a calibrated ensemble.

## 8.4 Prediction result schema

A published forecast contains: forecast ID; sport/competition/season/match; target and horizon; outcome classes/units; probability distribution or quantiles; optional point summary; lineup/participation assumptions; confidence/abstention code; input state and feature snapshot IDs; source event/evidence IDs; as-of/publication/generated times; freshness; model/calibrator/feature versions; and correction/supersedes link.

Team outputs may include win/draw/loss, total/side score ranges, expected goals/runs and full-match scenario distribution. Player outputs include probability of appearing/starting, expected minutes/overs, and conditional/unconditional distributions for supported stats. Never expose a player prop unsupported by provider rights, reliable history or validated target metrics.

Tournament projections run on versioned Monte Carlo simulation with fixed seed/engine version for reproducibility; record fixture/result snapshot, rules, number of simulations and confidence interval. Reproducibility does not imply certainty.

# 9. Capacity model and scale-up/scale-out plan

## 9.1 Capacity is a workload vector

Do not size from account count alone. For each geography/sport/competition define:
- registered accounts, DAU/MAU and peak active users;
- peak simultaneous API users, stream connections and subscribed matches;
- API calls per active user per second, read/write mix and payload size;
- matches live concurrently, events per match per second, provider burst/correction rate;
- subscribers per hot match, fanout messages/second and bytes/second;
- forecast triggers/second, model latency, CPU/GPU and memory per inference;
- research jobs/minute, retrieval throughput and LLM tokens/cost budget;
- history retention, replay window, snapshots/day and analytics/training batch size.

Sizing equations:
- API peak RPS = peak active requesters × measured requests per requester per second.
- Provider ingest rate = sum of live matches × measured event rate per match, plus documented burst/correction headroom.
- Fanout messages/sec = sum over live matches (subscribers × update rate); egress bytes/sec = messages/sec × encoded average payload size.
- Inference concurrency = forecast trigger rate × measured service time, adjusted for batching, cache hits and burst distribution.
- Storage/day = raw event volume + normalized event volume + projections + forecasts + indexes, multiplied by retention/replication policy.

Measure each factor with real usage/load traces. Do not assume one stream event per subscriber is an efficient architecture; fanout layers and delta/coalesced updates are required for hot matches.

## 9.2 Vertical scaling

First profile CPU, memory, disk IOPS, DB locks/pool, network and garbage collection. Increase instance class/resources only for the measured saturated resource; benchmark cost/performance and keep safe resource headroom. Vertical scaling is appropriate for prototype/single-region stateful services and can be a quick capacity step. It has a hard machine ceiling, larger failure blast radius, and often requires restart/failover. It is not a billion-user end state.

## 9.3 Horizontal scaling

- **API:** stateless replicas behind regional load balancers; autoscale on CPU plus request concurrency/latency; share no local session state.
- **Provider adapters:** isolated worker pools per provider/sport with provider-specific quotas and backpressure.
- **Event processing:** partition log by match key, consumer groups by projection/model task, scale partitions and workers with queue lag; maintain per-match ordering.
- **Prediction inference:** independent pools by sport/model family, scale by queue depth, target latency and concurrency. Batch offline training; keep live inference bounded and prioritize critical updates.
- **Agent/research:** separate low-priority queues, per-provider/token budget and concurrency caps; never contend with score ingestion.
- **Reads:** CDN and regional cache/read replicas/read projections; avoid cross-region origin reads for every poll.
- **Realtime fanout:** regional gateways with subscription index, bounded buffers and backpressure. Load-test hot-match concentration and reconnect storms.
- **Database:** connection pool limits, read replicas and time/range partitioning first; shard when measured writes/storage or maintenance windows exceed a single cluster. Keep migrations and backfills bounded.

Autoscaling must have maximums, cool-down, queue-age alerts and graceful overload behavior. Scale-out does not cure a hot key, inefficient query or provider rate limit.

## 9.4 Load-bearing acceptance profile

Before implementation claims capacity, Product/Platform must fill a reviewed workload table for launch, 10x and target scale. Include ordinary peak and a hot final/tournament spike, regional loss, provider delay and mass reconnect. For each scenario record offered load, sustainable load, p50/p95/p99, error/stale rate, queue lag, recovery and monthly cost. Set headroom and failover capacity from measured burst and regional-loss scenarios, not arbitrary instance counts. Initial proposal: sustain at least 1.5x the agreed normal peak for 30 minutes without breaching correctness SLOs; survive the agreed hot-match profile and recover within the approved RTO/RPO. These multipliers and RTO/RPO are decision inputs, not verified current capacity.

## 9.5 Scale decision and rollout

Start with vertical tuning and simple replicas while single-region traffic is small. Add durable streaming and CQRS when replay, write/read contention or fanout measurements require them. Add cells, partitioned data and multi-region failover only after single-region soak and operational readiness. For every migration, dual-read/compare or shadow traffic, verify event and prediction parity, provide rollback and preserve as-of snapshots. Never conduct destructive schema/data migrations during a live tournament without rehearsed rollback.

# 10. Decision register for the LLD

| Area | Decision | Rationale | Trade-off / status |
|---|---|---|---|
| API split | REST for query/control, SSE first for one-way live updates; WebSocket only for bidirectional interaction | REST is simple/cacheable; SSE is reconnectable and operationally lighter for server-to-client updates | SSE connection scale and proxy limits must be tested; current API is not this architecture yet |
| Event delivery | At-least-once durable log plus idempotent consumer effects | Providers retry and correct; exactly-once transport is not reliable as a cross-system guarantee | Dedupe keys and replay tooling are required |
| Database/read path | Relational writes plus derived projections/read replicas; partition/shard later | Fits current PostgreSQL foundation while isolating hot read load | Projection lag means expose sequence/freshness; sharding adds operational burden |
| Raw data | Immutable encrypted object archive, referenced by hash from normalized events | Reprocess after parser/source corrections and retain lineage | Storage/retention/licensing costs; deletion/rights policy must be designed |
| Cache | Regional cache for public stable data and versioned live snapshots with short freshness deadline | Reduces repeated hot fixture reads | Cache is never truth; invalidation and stampede protection are needed |
| Scaling order | Profile, vertically resize the bottleneck, horizontally replicate stateless work, then partition state | Minimizes premature complexity while preserving a scale path | Vertical growth is finite; horizontal state ownership is complex |
| Model/agent boundary | LLM agents return cited structured evidence; deterministic validation + statistical models own numeric output | Reproducibility, calibration and auditability | More pipeline stages and explicit abstentions, but safer outputs |
| Competition onboarding | Registry/config plus sport-owned schema and rule adapters | Many tournaments can share a sport implementation without collapsing distinct rules | New sport still requires custom data/model/test work |
| Vendor selection | Provider/broker/cloud vendor-neutral contracts; select vendor only after coverage, SLA, rights and cost evaluation | Avoid lock-in and unsupported assumptions | Adapter abstraction adds some upfront work; actual provider not yet selected |
| Observability | OpenTelemetry-compatible traces/metrics/logs correlated by event, match and forecast IDs | Needed to find whether latency came from provider, queue, projection, model or fanout | High-cardinality data can be expensive; cardinality and retention must be bounded |


# Global product capabilities reflected in the LLD

The sourced market benchmark and feature catalog is in [`COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md`](COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md). The canonical data model should support sport/competition/season hierarchy, localized entity aliases, provider coverage metadata, user subscriptions/preferences, alert policies, and immutable forecast snapshots. Implement score/event correctness and forecast outputs as separate contracts. Each forecast identifies its sport, competition, horizon (pre-match, in-play, player, or tournament), as-of timestamp, model/data versions, calibration metadata, uncertainty, freshness, and citations/evidence lineage. Media, tracking, and betting features are gated by rights and regulatory review.

# RAG source registry and public-feed crawl increment

Implementation details, endpoints, safeguards and explicit coverage limits are in [`RAG_CRAWLER.md`](RAG_CRAWLER.md). The ingestion contract now accepts a generic sport slug plus optional competition, season, language and entity IDs. Source registration records an RSS/Atom URL, terms URL, jurisdiction-independent topic scope, crawl interval, and approval state. Only approved, enabled source rows are eligible for scheduled crawl jobs. Crawls fetch feed XML only, obey `robots.txt`, reject non-HTTPS/private-address/redirect targets, stay on the registered host, apply a host interval and bounded payload/item sizes, and store excerpts with source URL and timestamps. Full-text article extraction is not enabled.

The normalized tables are `research_sources`, `research_documents`, `research_document_entities`, and `research_chunks`; migration `0015_research_source_catalog` adds the source registry and indexed retrieval fields. The worker's research timer queues due sources; `research_source_crawl` jobs fetch them and call the same source-attributed document ingester used by manual ingestion. ETag/Last-Modified and content hashes reduce repeat downloads and duplicate chunks.

At present, `sport_scope=all` is a content taxonomy value, not proof that a source covers every sport. The user/project must still curate and approve feeds. Feed excerpts can be incomplete; retrieval never promotes prose into verified score, lineup, or performance state automatically. To expand coverage, add licensed provider/search connectors, reviewed sources by language/competition, entity alias resolution, structured claim verification, and measured retrieval evaluation. PostgreSQL JSON embeddings with a bounded local scan remain local-validation storage; a dedicated retrieval index and queue/worker scaling are required before large-corpus public load.
