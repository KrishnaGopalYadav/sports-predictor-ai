# Sports data provider integration

The worker deliberately consumes a **normalized internal contract**. It does not assume that a vendor's JSON response matches this schema. A vendor-specific adapter must map the licensed provider response into these shapes before the worker ingests it.

## Configuration

Copy the relevant values into the local untracked `.env` file (never commit real tokens):

```dotenv
INGESTION_API_TOKEN=generate-a-long-random-local-secret
CRICKET_PROVIDER_NAME=your_cricket_provider
CRICKET_PROVIDER_TOKEN=
CRICKET_FIXTURE_FEED_URL=
CRICKET_LIVE_FEED_URL_TEMPLATE=
FOOTBALL_PROVIDER_NAME=your_football_provider
FOOTBALL_PROVIDER_TOKEN=
FOOTBALL_FIXTURE_FEED_URL=
FOOTBALL_LIVE_FEED_URL_TEMPLATE=
RESEARCH_FEED_URL=
RESEARCH_PROVIDER_TOKEN=
FIXTURE_POLL_SECONDS=900
LIVE_POLL_SECONDS=15
RESEARCH_POLL_SECONDS=3600
PREDICTION_REFRESH_SECONDS=21600
```

The feed URLs must be reachable from the worker container. Tokens are sent as HTTP Bearer credentials. Never put tokens in URLs, fixture payloads, source URLs, logs, screenshots or Git. The Operations page's provider diagnostics intentionally reports only whether a token is configured.

## Fixture feed contract

A fixture URL returns an object with a `fixtures` array:

```json
{
  "fixtures": [
    {
      "external_id": "provider-stable-fixture-id",
      "scheduled_at": "2026-12-20T14:00:00Z",
      "home_team": "Home team",
      "away_team": "Away team",
      "competition": "Competition name",
      "season": "2026",
      "status": "scheduled"
    }
  ]
}
```

Allowed statuses are the application's `MatchStatus` values. Use a stable provider fixture ID. Provider identity is namespaced in storage, so the same external ID from two providers does not collide. A provider adapter must normalize team names/IDs consistently and must not map a postponed/cancelled fixture to a completed match.

## Live feed contract

The live URL template substitutes `{match_id}` (internal ID) and `{external_id}` (namespaced provider fixture ID). The response contains an ordered `events` array:

```json
{
  "stale_after_seconds": 45,
  "events": [
    {
      "external_event_id": "provider-stable-event-id",
      "sequence_no": 123,
      "occurred_at": "2026-12-20T14:31:05Z",
      "event_type": "score_update",
      "state": {
        "home_score": 1,
        "away_score": 0,
        "minute": 32
      }
    }
  ]
}
```

For cricket, the state used by the experimental chase estimator requires `runs`, `wickets`, `balls_remaining`, `target` and `batting_team` (`home` or `away`). For football, it requires `home_score`, `away_score` and `minute`. Events are immutable and deduplicated by match/provider/event ID. Out-of-order events are retained for audit but must not overwrite a newer materialized state.

## Research feed contract

The research feed returns `documents[]`, each with `sport`, `title`, `source_name`, `source_url`, optional ISO-8601 `published_at`, and `content` (at least 40 characters). Only ingest sources whose terms permit automated retrieval, storage, embedding and derived use. Preserve the original publication timestamp and source URL. Do not treat social posts or unverified rumours as confirmed player availability.

## Provider selection and go-live checklist

Before enabling a provider, record its supported competitions, historical depth, fixture coverage, live event latency, lineup/injury coverage, rate limits, attribution requirements, storage/redistribution rights, derived-data/model-training rights, retention limits, uptime commitments and commercial cost. A free API tier is not automatically licensed for a public commercial product.

The `GET /api/v1/providers/status` endpoint and Operations page report configuration plus the age of the latest persisted fixture sync/live event/research document. They do **not** actively probe vendor uptime or certify that a feed is complete. A feed marked configured is not necessarily operational.

No vendor has been selected or activated by this change. Once a vendor is selected, implement and test a dedicated adapter, contract fixtures, rate-limit handling, retry/backoff, pagination, correction/cancellation reconciliation and provider-specific authentication. Keep normalized storage independent of vendor schemas.

## Safety and prediction-time rules

- Keep `APP_ENV=local` for local development. Production must set a non-empty `INGESTION_API_TOKEN` and a unique strong secret.
- Never infer a match, score, lineup or injury update when the provider is unavailable.
- Retain provider event timestamps and ingestion timestamps separately.
- Predictions must use only facts published/received by their `as_of` cutoff.
- Final results enter historical training features only after verification and match completion.
- In-play estimates remain labelled experimental until calibrated on chronological held-out live snapshots.


## Sportmonks fixture adapter

A first-party adapter is available for Sportmonks Cricket API v2.0 and Football API v3. It is activated only when the worker receives SPORTMONKS_API_TOKEN. The worker fetches the next 90 calendar days, follows provider pagination, normalizes stable fixture IDs/team names/statuses, and sends records through the existing idempotent fixture-sync path.

Optional local configuration:

    SPORTMONKS_API_TOKEN=your_private_token
    SPORTMONKS_FOOTBALL_LEAGUE_IDS=501,271

The token is passed only to Sportmonks requests; it is not written into provider payloads or application logs. Football league IDs are optional; when omitted, the adapter requests the leagues enabled for that subscription. The Cricket adapter requests the provider's available leagues for the same date window. The Operations page marks fixture ingestion configured when this token is present, but freshness still depends on a successful persisted sync.

The adapter includes bounded pagination, same-provider-host pagination validation, HTTP 429/5xx retry/backoff, and fixture normalizers. It deliberately does not claim that provider access includes every league: the subscription's actual coverage controls the returned data. A token can be valid while a competition is not included in the account.

**Live event polling is not yet implemented through Sportmonks.** The existing normalized live-event feed remains the live adapter contract; a separate Sportmonks live adapter must map cricket deliveries and football events into immutable internal event IDs and tested in-play state updates before enabling it.

The direct API adapter uses Sportmonks' documented endpoints and response shapes:
- Cricket fixtures: API v2.0 fixtures with localteam/visitorteam/league/season includes and starts_between filtering.
- Football fixtures: API v3 fixtures/between/{start_date}/{end_date} with participants/league/season/state includes and optional fixtureLeagues filter.
- Football date windows are kept below the provider's 100-day maximum.

Review the current provider terms, competition coverage, rate limits and storage/derived-use rights before using this adapter beyond private testing.


## Sportmonks live ingestion

When `SPORTMONKS_API_TOKEN` is set, the worker polls Cricket API v2 livescores (including innings runs, balls, batting, bowling and lineup data) and Football API v3 in-play livescores (participants, events, state, scores and periods). Provider fixture IDs are reconciled to previously synced matches using the stable `sportmonks_cricket:<id>` / `sportmonks_football:<id>` external identity. Unknown live fixtures are not auto-created; run fixture sync first.

Ball and event IDs are stored as immutable provider event IDs. A separate score-snapshot event advances the current state. The existing deduplication, out-of-order protection, live prediction snapshot and notification pipeline is reused. Football scores are read only from the provider's `CURRENT` score entries and explicit home/away labels; period totals are not summed. Cricket chase targets use an explicit provider target when available, otherwise the prior innings total plus one. This fallback does not model DLS revisions. Missing values remain missing rather than being guessed.

The worker uses polling, not provider push/webhooks. Provider update timestamps are used where available; otherwise snapshot time is the local observation time. Live probabilities remain experimental and uncalibrated. Provider subscription coverage and rate limits determine actual match coverage and polling cadence.

Official references: [Cricket scoreboards and balls](https://docs.sportmonks.com/v2/cricket-api/relationships/scoreboards), [Football in-play livescores](https://docs.sportmonks.com/v3/endpoints-and-entities/endpoints/livescores/get-inplay-livescores), and [Football CURRENT score schema](https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/includes/scores).


## Completed Sportmonks scorecards

The worker periodically looks for completed Sportmonks fixtures whose structured result rows have not yet been stored. It fetches the final fixture detail and passes normalized data into the same completed-result endpoint used by other providers.

- Cricket: innings totals, batting and bowling player rows, legal balls, extras and winner/no-result mapping.
- Football: CURRENT home/away scores and player lineup details for minutes, goals, assists, shots, shots on target, accurate passes, tackles and saves.
- Existing match/team/player records are updated through the shared result persistence path. Once a scorecard is stored, the worker does not fetch it again on every poll.
- A result refresh job is queued after scorecard persistence. Post-match evaluation is queued only when a saved prediction exists and the result is valid for that sport's outcome classes.

The worker's cadence is controlled by `RESULT_POLL_SECONDS` (default 3600). It scans completed matches in descending date order and continues past already-enriched recent fixtures so older missing scorecards are not starved.

Cricket draws/no-results are not converted into a false home/away win. The current cricket prediction/evaluation classes are binary, so a drawn or no-result match is retained as such and excluded from binary prediction scoring. Provider-revised DLS targets and complete historical scorecard coverage depend on the subscription response.

Official references: [Cricket fixture includes and nested scorecards](https://docs.sportmonks.com/v2/cricket-api/our-api/fixtures/get-all-fixtures), [Cricket scoreboards](https://docs.sportmonks.com/v2/cricket-api/relationships/scoreboards), [Football fixture details](https://docs.sportmonks.com/v3/endpoints-and-entities/endpoints/fixtures/get-fixture-by-id), and [Football player fixture statistics](https://docs.sportmonks.com/v3/tutorials-and-guides/tutorials/statistics/fixture-statistics).


## Chronological probability calibration

Trained pre-match candidates now use three disjoint chronological windows:
1. Training window: fit model coefficients and feature scaling.
2. Calibration window: choose a softmax temperature from a bounded grid (0.50–3.00) by minimizing calibration log loss.
3. Untouched holdout window: report final log loss and Brier score after applying the selected temperature.

The registry stores calibration fixture IDs, window boundaries, calibration metrics and temperature separately from final holdout fixture IDs/metrics. Candidate promotion continues to require at least 20 untouched holdout fixtures and an identical holdout fixture set to the current champion; when both versions have calibration metadata, the calibration fixture IDs must also match. Temperature is not tuned on the final holdout, preventing the holdout from being used both to calibrate and evaluate the candidate.

This is a calibration safeguard, not a guarantee of future accuracy. The current model remains an interpretable team-form baseline; venue, lineup, injury, weather and player availability features still require broader verified data integration and walk-forward validation.


## Contextual pre-match feature set v2

Newly trained candidates use `team-form-v2`, which retains the previous strictly time-aware team form, scoring/conceding averages and rest days, and adds:
- Team win points at the target venue, where prior completed matches exist.
- Team results in the target competition, where prior completed matches exist.
- Recent form momentum (last three results compared with the preceding three).
- Coverage counts for venue and competition history so the model can distinguish a measured rate from missing evidence.

Every venue/competition feature is computed only from completed matches strictly before the target scheduled time. All additional source match IDs are included in the feature snapshot's provenance list and cutoff. Missing venue/competition history stays null in the snapshot and is mapped to zero only at the model-vector boundary, alongside explicit coverage counts.

The feature version is incremented rather than mutating old snapshots. Existing `team-form-v1` champions remain loadable and are served with their original 12-feature vector; new candidates use v2. This avoids silently changing the meaning or dimensionality of an already-promoted model.


## Experimental player forecasts v2

The player forecast endpoint now estimates rates per opportunity rather than averaging raw counts per appearance:
- Cricket batting: runs/fours/sixes per ball faced.
- Cricket bowling: wickets/runs conceded per legal ball.
- Football: goals/assists/shots/shots-on-target/tackles/saves/passes completed per minute played.

Recent appearances receive exponential decay weights (five-appearance half-life). Player-specific rates are shrunk toward the prior completed-match peer rate in the target competition when available, using a fixed prior exposure (120 balls for cricket or 900 minutes for football). Expected exposure defaults to the player's recency-weighted historical exposure and can be supplied for the target match. The response reports the player rate, peer prior, effective sample size, exposure and exact source match IDs.

For target fixtures, both the player history and peer prior use only completed matches scheduled strictly before the target. The endpoint still uses Poisson tails for threshold probabilities; these remain experimental and are not calibrated. The fixed shrinkage exposure and decay half-life are transparent heuristics, not fitted hyperparameters. The prior model version remains stored on existing prediction rows; new forecasts use `historical-player-shrinkage-v2`.


## Structured RAG evidence and context-aware model v3

Research documents may optionally include a `structured_evidence` array. Each item carries an evidence type, subject type/key, structured value, confidence and optional expiry. The document's match, source name, URL and publication time are attached automatically. The evidence is stored as **pending**; it is not treated as a fact until a reviewer verifies it.

Review workflow:
- `POST /api/v1/matches/{match_id}/evidence` to submit evidence directly.
- `GET /api/v1/evidence/review-queue?status=pending` or `status=conflicted` to review submissions.
- `POST /api/v1/evidence/{evidence_id}/verify?verified_by=...` to verify an unconflicted pending item.
- `POST /api/v1/evidence/{evidence_id}/resolve?decision=accept&reviewed_by=...` to accept one conflicting value and reject its siblings; use `decision=reject` to reject the conflict group.
- `GET /api/v1/matches/{match_id}/evidence?as_of=...` to retrieve verified evidence known at a specific time.

The evidence ledger records source observation time, reviewer verification time and the supplied reviewer identity. A backtest or prediction feature snapshot can use evidence only when it was published, observed, verified and not expired by that snapshot's as-of time. The reviewer identity is currently an audit field supplied to the API; role-based authorization for evidence review remains a pre-release security requirement. This prevents a report ingested or verified after a historical match from leaking backward into that match's training features. Conflicting claims are quarantined until a reviewer resolves them.

New candidates use `team-form-v3`, retaining v2 venue/competition/momentum features and adding confidence-weighted structured context:
- Home/away player-absence scores and evidence coverage.
- Home/away lineup confirmation and lineup-known flags.
- Rain probability, wind speed, pitch spin/seam indicators.
- Toss winner and bat/field decision.
- Evidence IDs, sources, URLs, confidence and timestamps retained in the feature snapshot for explanation.

Only structured, verified evidence types are mapped to numeric features; free text is not silently interpreted as a fact. The current mapping recognizes `player_availability`, `injury_status`, `availability`, `lineup_confirmation`, `lineup_status`, `weather`, `weather_forecast`, `pitch_condition` and `toss_result`. Values with confidence below 0.60 remain visible as retrieved evidence but do not influence numeric features. Team IDs should be supplied for player evidence when the player's current team affiliation may be stale.

Inference uses the current prediction timestamp (capped at kickoff) as its feature cutoff; historical training uses kickoff as its simulated cutoff. Existing `team-form-v1` and `team-form-v2` champions retain their original 12- and 25-feature vectors. New `team-form-v3` candidates use 42 features. This is a versioned upgrade; existing champions are not silently reinterpreted.

Structured evidence still requires an authorized human review process and trusted source integration. The document endpoint ingests supplied text and evidence; it does not crawl the web or independently verify a source. Evidence-derived features are experimental and require chronological backtesting before they can be trusted for production decisions.


## Rolling model monitoring, drift and rollback

Promoted champions are evaluated on later completed matches, using only predictions created before each match kickoff. The default rolling window is 90 days and the minimum sample size is 20. The monitor records log loss, multiclass Brier score, accuracy and expected calibration error (ECE), alongside the model's untouched holdout baseline.

- `healthy`: enough later results and no configured drift threshold exceeded.
- `warning`: rolling log loss or Brier score exceeds the holdout baseline by the configured relative/absolute tolerance, or ECE exceeds 0.15.
- `insufficient_data`: fewer than 20 eligible post-promotion predictions; this is not reported as healthy.

A warning with at least 35 eligible matches queues a candidate retraining job if no candidate or training job already exists. It never promotes a candidate automatically. Promotion remains explicit and requires the identical calibration and holdout fixture sets plus improvement in both holdout metrics.

Monitoring endpoints:
- `POST /api/v1/models/monitoring/refresh` to run a monitoring pass on demand.
- `GET /api/v1/models/{model_id}/monitoring` to inspect rolling history.
- `POST /api/v1/models/{model_id}/rollback` to manually restore a previously promoted model.

The worker refreshes monitoring on `MODEL_MONITORING_REFRESH_SECONDS` (default 86400). New promotions retain the previous champion as `previous_champion`; rollback switches the active champion pointer without deleting either version. This is a manual safety mechanism, not an automatic circuit breaker. It requires sufficient later results and human review before taking action.

 
## Verified match evidence and contextual feature set v3

Research documents may optionally include `structured_evidence` (or `metadata.structured_evidence`) tied to a known `match_id`. Each item contains an `evidence_type`, optional `subject_type`/`subject_key`, a JSON object `value`, and optional `confidence`/`expires_at`. Ingestion creates a pending evidence record; it does not become a prediction input automatically.

Evidence lifecycle:
- `POST /api/v1/matches/{match_id}/evidence` records a claim.
- `GET /api/v1/evidence/review-queue?status=pending|conflicted` lists claims awaiting review.
- `POST /api/v1/evidence/{id}/verify?verified_by=...` verifies an unconflicted claim.
- `POST /api/v1/evidence/{id}/resolve?decision=accept|reject&reviewed_by=...` resolves a conflict group.
- `GET /api/v1/matches/{match_id}/evidence?as_of=...` returns verified, observed, published and unexpired claims available at the cutoff.

A separate `verified_at` timestamp is persisted. Historical features require both observation and verification to have happened by the feature's as-of cutoff. Existing verified records from before this migration have no verification timestamp and are intentionally excluded rather than retroactively treated as reviewed.

New candidates use `team-form-v3`, which extends v2 with verified player availability, lineup-known/confirmed, weather, pitch and toss context features with confidence/coverage indicators and evidence provenance. Evidence with confidence below 0.6 is retained for provenance but does not influence numeric context features. Unsupported or ambiguous subject-to-team mappings do not change team-level availability features.

Inference uses the earlier of current prediction time and scheduled kickoff as its evidence cutoff. Chronological training uses each historical target's kickoff as the simulated cutoff. v1 and v2 champions retain their original 12- and 25-feature vectors; v3 uses a 42-feature vector.

Human verification is currently a local research-workspace workflow, not production role-based approval. Do not expose the review endpoints publicly until authentication, authorization and reviewer audit controls are complete. Evidence features remain experimental and require source coverage, feature ablation and calibration validation.


## Fixture state reconciliation

A provider sync may re-send delayed fixture snapshots. The normalized fixture ingestion protects terminal `completed` and `cancelled` matches from regressing to `scheduled` or `live`; terminal-to-terminal corrections (for example, a cancelled fixture later confirmed completed) remain possible. The sync response and provider-sync audit detail report how many regressions were prevented. A provider that legitimately reopens a terminal fixture should use a new stable fixture identity or a separately reviewed correction workflow rather than relying on a stale status payload.


## Live probability prior adjustment

Live event ingestion now looks up the latest pre-match prediction created strictly before scheduled kickoff. When available, the score-state heuristic combines its current-state distribution with that frozen pre-match prior and stores the source prediction ID, model version and prior probabilities in the live snapshot. This prevents the in-play estimate from ignoring the team's pre-match strength entirely.

If no valid pre-match prediction exists, the system retains the original score-state-only heuristic and reports that no prior was used. The prior-adjusted version is still explicitly experimental and uncalibrated; multiplying normalized prior and score-state distributions is a transparent heuristic combination, not a trained Bayesian likelihood model. It must be evaluated against chronological ball-by-ball/score-event backtests before any production accuracy claim.


## Live prediction evaluation after match completion

Every persisted live probability snapshot is frozen with its score state and model version. When a match with live snapshots is marked completed or its final scorecard is ingested, the worker queues `live_prediction_evaluation`. The evaluator scores each snapshot once against the final result and stores log loss, multiclass Brier score, predicted class and confidence in `live_prediction_evaluations`. Re-running the job is idempotent; frozen probabilities are never overwritten.

Read per-match results from `GET /api/v1/matches/{match_id}/live/evaluations` and aggregated model-version metrics/confidence buckets from `GET /api/v1/live/evaluations/summary?sport=cricket|football`. The Model Lab displays these observed results. Confidence buckets compare the winning predicted probability with empirical accuracy; they are diagnostics, not a guarantee of calibration. Meaningful calibration claims still require sufficient real completed matches, representative competition coverage and chronological evaluation.
