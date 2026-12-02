# Integrated implementation programme

This increment adds provider-neutral foundations across fixture discovery, live event persistence, experimental in-play forecasts, source-grounded retrieval, jobs and notifications. It deliberately does not claim real provider connectivity, trained models, automatic web crawling or physical-device QA without provider access and credentials.

## Provider-normalized fixture contract

POST /api/v1/providers/fixtures/sync with provider, sport (cricket or football), and fixtures. Each fixture has a stable external_id, timezone-aware scheduled_at, home_team, away_team, and optional competition, season, status and result. The endpoint idempotently upserts teams, competitions and matches and records a sync audit. It does not call a third-party provider.

Set INGESTION_API_TOKEN to require the X-Ingestion-Token header for fixture and live ingestion.

## Live events

POST /api/v1/matches/{match_id}/live/events with provider and events. Each event has a unique external_event_id, occurred_at and a normalized state object. Events are deduplicated; older events are retained for audit but cannot roll back the live state.

Football state fields: home_score, away_score, minute, optional home_red_cards and away_red_cards.
Cricket chase state fields: runs, wickets, balls_remaining, target, batting_team (home or away).

The stored in-play forecasts use an experimental transparent heuristic named inplay-heuristic-v1. They are not trained or calibrated probabilities. The API suppresses a prediction when the feed is stale. Real deployment requires provider-specific adapters, polling/webhooks, feed contract tests and calibrated in-play models.

## RAG and research

POST /api/v1/research/documents ingests source-attributed text, chunks it, stores provenance and attempts local embeddings through Ollama. Defaults are OLLAMA_EMBEDDING_URL=http://localhost:11434/api/embed and OLLAMA_EMBEDDING_MODEL=nomic-embed-text. POST /api/v1/research/search performs vector cosine retrieval when embeddings are available and lexical fallback otherwise. Both enforce fetched/published as-of cutoffs and return source citations.

This is a RAG ingestion/retrieval foundation, not an autonomous web crawler. Permitted official/news connectors must fetch and normalize content before ingestion. Production use still needs retrieval recall, citation correctness, freshness, hallucination and abstention evaluations.

## Background work and notifications

POST /api/v1/jobs queues supported job types; GET /api/v1/jobs lists them. Run python -m app.worker in a separate backend process. Post-match evaluation and notification record creation have handlers. Provider fixture/live refresh, model training and research ingestion fail visibly and retry until their specific adapters/handlers are configured. GET /api/v1/notifications lists persisted notifications; POST /api/v1/notifications/{id}/read marks one read. Actual FCM/APNs/Web Push delivery requires device subscriptions and credentials.

## Remaining completion gates

- Connect licensed cricket and football fixture/live providers, implement provider-specific polling/webhook adapters, coverage checks, retries and rate-limit handling.
- Train pre-match, player and in-play models on verified historical data; run leakage-safe walk-forward validation and calibration before promoting.
- Automate source discovery using permitted feeds, verify claims, enforce rights/expiry and evaluate RAG.
- Add authentication/authorization and user-scoped notification subscriptions before public exposure.
- Add SSE/WebSocket live delivery and push notifications.
- Complete separate-page workflows, responsive accessibility and error/offline states.
- Complete signed Android/iOS/macOS/Windows builds and real-device installation/update tests.
- Add monitoring, security review, backup/restore drills and full private 2–3 month validation.

Keep production deployment gates disabled. Never fabricate fixtures, claim uncalibrated forecasts as reliable, or use information published after a prediction cutoff.
