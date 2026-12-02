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
