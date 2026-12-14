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

POST /api/v1/research/documents ingests source-attributed text, chunks it, stores provenance and attempts local embeddings through Ollama. Defaults are OLLAMA_EMBEDDING_URL=http://localhost:11434/api/embed and OLLAMA_EMBEDDING_MODEL=nomic-embed-text. POST /api/v1/research/search performs vector cosine retrieval when embeddings are available and lexical fallback otherwise. Research metadata supports generic sport slugs, competition/season, language and entity filters, with fetched/published as-of cutoffs and source citations.

`docs/RAG_CRAWLER.md` documents the admin-approved RSS/Atom source registry and crawl worker. It fetches feed excerpts only, requires recorded terms and explicit approval, respects robots.txt, enforces HTTPS/public-host and same-host controls, and records freshness and crawl status. This is not an unrestricted or exhaustive web crawler. Production still needs a reviewed global source inventory, licensed search/provider connectors, entity resolution, source coverage monitoring, and retrieval/citation/freshness/hallucination/abstention evaluations.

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


## Configurable normalized provider polling

The worker now polls configured normalized JSON feeds. This is a provider adapter boundary, not a hard-coded integration with a specific commercial data vendor.

- CRICKET_FIXTURE_FEED_URL and FOOTBALL_FIXTURE_FEED_URL return JSON with a fixtures array matching the fixture sync contract.
- CRICKET_LIVE_FEED_URL_TEMPLATE and FOOTBALL_LIVE_FEED_URL_TEMPLATE accept the {match_id} placeholder and return an events array matching the live event contract.
- CRICKET_PROVIDER_NAME / FOOTBALL_PROVIDER_NAME and CRICKET_PROVIDER_TOKEN / FOOTBALL_PROVIDER_TOKEN identify/authenticate the corresponding feeds.
- RESEARCH_FEED_URL returns a documents array matching the research document ingestion contract; RESEARCH_PROVIDER_TOKEN authenticates it.
- INGESTION_API_TOKEN protects the internal ingestion endpoints.
- FIXTURE_POLL_SECONDS defaults to 900, LIVE_POLL_SECONDS to 15, and RESEARCH_POLL_SECONDS to 3600.
- Start a separate worker process with python -m app.worker.

A vendor-specific adapter must still map that vendor's real API schema, pagination, rate limits, correction events, coverage and licensing terms to these normalized contracts. Until the feed URLs and tokens are configured, the worker logs that the feed is not configured and does not invent data.

## Trained pre-match team-form candidate

A dependency-free chronological softmax candidate trainer is available through POST /api/v1/models/train. It builds time-aware team-form feature snapshots from completed historical matches, uses an 80/20 chronological train/holdout split, and persists candidate coefficients, feature normalization, holdout fixture IDs, log loss and Brier score. Supported results include home/away/draw and provider winner team names.

GET /api/v1/models lists candidates and champions. POST /api/v1/models/{id}/promote is explicit; if a champion exists, the candidate must be evaluated on exactly the same holdout fixture IDs and improve both log loss and Brier score. POST /api/v1/matches/{id}/predict-trained uses only the promoted champion. Training is a small interpretable team-form baseline, not a sophisticated final model; player-specific trained models, probability calibration, subgroup validation and larger feature sets remain outstanding.


## Verified final scorecard ingestion and future-feature propagation

- POST /api/v1/matches/{match_id}/results accepts a normalized result_data object and persists final cricket innings, batting/bowling scorecards, football match scores/xG and football player-match statistics.
- Fixture sync accepts the same normalized result_data field when a fixture is marked completed.
- Completion transitions enqueue frozen-prediction evaluation when a pre-match prediction exists, and enqueue a model-training candidate job once the sport has at least 30 completed matches.
- The normalized cricket result_data shape has innings[] entries with innings_number, batting_team, runs, wickets, legal_balls, extras, batting[] and bowling[].
- The normalized football result_data shape has match_stats (home_goals, away_goals, optional home_xg/away_xg) and players[] with player_name, team_name, minutes_played and available event statistics.
- The persisted structured records feed the existing time-aware feature builder and historical player forecast endpoint for future matches. Only completed matches scheduled strictly before a target are eligible.


## Player-history forecasts and grounded RAG answers

- POST /api/v1/players/{player_id}/historical-forecast calculates an experimental Poisson rate forecast from persisted cricket batting/bowling or football player-match statistics. With a target match, only completed performances strictly before its scheduled time are eligible; source match IDs, sample size and cutoff are returned and a PlayerPrediction record is saved.
- This is a historical-data-derived baseline, not a fitted/calibrated player model. Lineup/availability uncertainty and role/competition-specific training remain outstanding.
- POST /api/v1/research/answer retrieves as-of-filtered evidence and, when OLLAMA_CHAT_URL is configured, passes only retrieved chunks to a local Ollama chat model with source-grounding and abstention instructions. It returns explicit citations. Without a configured chat model, it returns retrieved context without inventing an answer.
- Configure OLLAMA_CHAT_URL and OLLAMA_CHAT_MODEL to enable local answer generation.

## Upcoming prediction refresh and final scorecard propagation

- POST /api/v1/predictions/generate-upcoming generates or refreshes predictions for future scheduled fixtures using the promoted champion and the latest completed-match features.
- GET /api/v1/matches/upcoming/predictions lists fixtures with their latest persisted probabilities.
- The worker refreshes future predictions on a configurable interval and after new match completion. Existing predictions are not duplicated if the champion and feature snapshot have not changed.
- POST /api/v1/matches/{match_id}/results accepts normalized final cricket innings/batting/bowling data or football match/player statistics. The same result_data object can be included in a completed fixture sync.
- Completed scorecards are persisted into structured sport-specific tables, so team-form features and historical player forecasts can use the verified result in subsequent matches. The feature builder enforces the target match's strict historical cutoff.


## Local Compose operation

Docker Compose now includes a dedicated worker service alongside PostgreSQL, API and frontend. The worker reads the normalized feed URLs/tokens and polling intervals from environment variables, writes fixtures/live events/final scorecards to the same PostgreSQL database, refreshes future predictions and runs queued post-match/model jobs. Start the local stack with docker compose up --build; with no provider URLs configured, it will log that feeds are unconfigured and will not synthesize matches.

The fixture calendar's prediction view is backed by GET /api/v1/matches/upcoming/predictions. Use POST /api/v1/predictions/generate-upcoming to generate or refresh future predictions immediately after promoting a champion.
