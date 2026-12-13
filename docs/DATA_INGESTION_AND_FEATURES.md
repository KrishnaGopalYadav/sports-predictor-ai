# Historical data ingestion and time-aware features

## Cricsheet T20

The Cricsheet adapter reads JSON members directly from the ZIP archive (it does not extract untrusted archive paths), validates the two-team/T20/date/delivery requirements, writes normalized JSONL plus a manifest, and can persist match, roster, innings, batting, bowling, delivery-event and observed player-team affiliation records.

```bash
cd backend
python -m app.ingestion.cricsheet --source /path/to/t20s_json.zip --output /app/data/processed/cricsheet
python -m app.ingestion.cricsheet --source /path/to/t20s_json.zip --output /app/data/processed/cricsheet --load-db
```

## StatsBomb Open Data

The StatsBomb adapter accepts a local Open Data checkout with `data/matches` and `data/events`. It normalizes completed matches, player event aggregates, expected goals and raw event payloads. With `--load-db`, it persists match, team, competition, venue, player, match-event, football match-stat and football player-match-stat records. Provider-scoped external identities make repeat imports idempotent.

```bash
cd backend
python -m app.ingestion.statsbomb --source /path/to/StatsBomb --output /app/data/processed/statsbomb
python -m app.ingestion.statsbomb --source /path/to/StatsBomb --output /app/data/processed/statsbomb --load-db
```

Respect the StatsBomb Open Data licence and attribution requirements. No commercial feed or live-data provider is implied by these local adapters.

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
