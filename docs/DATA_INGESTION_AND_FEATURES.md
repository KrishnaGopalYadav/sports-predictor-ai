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

## Walk-forward Elo backtesting

The current backtest replays completed fixtures in kickoff order. Each prediction is generated from ratings learned only from earlier kickoff times; all fixtures at the same kickoff time are predicted before any of their results update ratings. Per-match probabilities, pre-match ratings, final ratings, Log Loss and Brier score are persisted.

```bash
curl -X POST http://localhost:8000/api/v1/backtests/elo \
  -H "Content-Type: application/json" \
  -d '{"sport":"football","k_factor":20,"home_advantage":55}'
curl http://localhost:8000/api/v1/backtests/1
```

This is a chronological Elo replay baseline, not a trained machine-learning model. Feature-based model training, calibration and champion promotion remain separate gates.
