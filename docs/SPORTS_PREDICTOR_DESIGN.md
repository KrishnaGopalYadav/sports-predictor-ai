# Sports Predictor AI — Product & Engineering Design

**Status:** Private local validation / research phase  
**Target observation period:** 2–3 months with real matches  
**Sports:** Cricket and Football  
**Primary objective:** Build a measurable, continuously improving prediction system before any public release.

---

## 1. Product vision

Sports Predictor AI is a sports intelligence system that accepts two teams and returns probabilistic predictions for the match and selected players.

The product should answer four questions:

1. **Who is more likely to win?**
2. **How strong is that probability and how well calibrated is it?**
3. **Which players are likely to perform and what outcomes are probable?**
4. **What changed in the model's view of the match, and why?**

The long-term differentiator is not simply a model with a high historical accuracy. It is a controlled learning loop that continuously incorporates new evidence, evaluates its own predictions, diagnoses errors, and only adopts model changes that survive time-aware validation.

---

# 2. Product principles

## 2.1 Probability, not certainty

The system must say `Team A: 64%` rather than `Team A will win`.

A probability is useful only if it is calibrated. If the system historically assigns 70% to a collection of matches, approximately 70% of those matches should be won by the predicted side over a sufficiently large sample.

## 2.2 Data freshness matters

A player's form from six months ago should not have the same influence as a confirmed lineup, injury update or last five matches.

Every dynamic fact should have:

- source;
- observation time;
- publication time where available;
- confidence;
- freshness/expiry policy;
- provenance;
- conflict status.

## 2.3 The LLM is not the prediction model

An LLM can research, extract and explain information. It should not be allowed to invent probabilities or directly modify model weights.

```text
Web/API
  -> evidence
  -> validation
  -> structured state
  -> features
  -> statistical/ML model
  -> calibration
  -> probability
  -> explanation
```

## 2.4 Every prediction must be reproducible

A prediction must store the model version and the feature/data snapshot used to create it. Months later we should be able to answer: **Why did the system predict 64%?**

## 2.5 Accuracy is an engineering metric

We will not judge the system by accuracy alone. Primary metrics include:

- Log Loss;
- Brier Score;
- calibration error;
- reliability curves;
- ROC-AUC where appropriate;
- ranked probability score for multi-class football outcomes;
- expected goals error;
- player outcome calibration;
- performance by confidence bucket;
- performance by competition, venue and match context;
- prediction drift;
- data quality and freshness.

---

# 3. R1 — Reliable prediction foundation

R1 is the first operational release and should remain private/local during the observation period.

## R1 objective

Create a complete prediction pipeline whose output can be tested against real future matches.

### R1 cricket scope

Start with T20 cricket because the format has a relatively clear match target, rich ball-by-ball data and a large amount of historical information.

R1 should include:

- team strength;
- recent form;
- venue effects;
- toss where applicable;
- innings/phase performance;
- batting strength;
- bowling strength;
- player availability;
- expected playing XI;
- player recent form;
- opponent matchup features;
- contextual features such as chase/defend state for live prediction;
- win probability;
- player performance distributions.

### R1 football scope

Start with one competition, preferably the Premier League, to keep data definitions and validation controlled.

R1 should include:

- home advantage;
- team attack/defence strength;
- Elo-style rating;
- recent form;
- goals scored/conceded;
- xG/xGA when available;
- shots and shots on target;
- rest days;
- home/away performance;
- player availability;
- expected lineup;
- win/draw/loss probability;
- expected goals;
- scoreline distribution;
- selected player outcome probabilities.

---

# 4. R1 model architecture

Do not start with one giant neural network.

Use a layered modelling strategy so every component can be evaluated independently.

## Cricket

Candidate models:

1. baseline historical rates;
2. Elo/Glicko-like team rating;
3. logistic regression;
4. gradient-boosted trees;
5. hierarchical/team-player model;
6. Monte Carlo match simulation;
7. calibrated ensemble.

The initial production candidate should favour interpretable statistical/ML models over unnecessary complexity.

## Football

Candidate models:

1. Elo baseline;
2. Poisson goals model;
3. Dixon-Coles style adjustment;
4. logistic/softmax classifier;
5. gradient-boosted model;
6. expected-goals model;
7. calibrated ensemble.

A model should only be promoted when it improves out-of-sample performance, not because it is newer or more complex.

---

# 5. Player-performance prediction

Team win prediction and player prediction are related but different problems.

## Cricket examples

For a batter:

- probability of 20+ runs;
- probability of 30+;
- probability of 50+;
- probability of 75+;
- expected runs;
- expected boundaries;
- dismissal probability.

For a bowler:

- probability of 1+ wicket;
- 2+ wickets;
- 3+ wickets;
- expected wickets;
- expected economy;
- expected overs.

## Football examples

For a player:

- goal probability;
- assist probability;
- shots;
- shots on target;
- key passes;
- expected goals;
- expected assists;
- minutes played;
- clean-sheet contribution where applicable.

Player predictions must condition on expected playing time and lineup probability. A player who may not start must not receive the same prediction as a confirmed starter.

---

# 6. R2 — Continuous self-learning system

R2 is the major differentiator.

The system should automatically learn from every completed match, but learning must be controlled.

## R2 lifecycle

```text
                MATCH COMPLETES
                       |
                       v
                Match detector
                       |
                       v
               Data collection
             /       |        \
          score    players     web
             \       |        /
                       v
                Evidence layer
                       |
                       v
              Validation + merge
                       |
                       v
             Sports knowledge state
                       |
                       v
               Feature generation
                       |
             +---------+---------+
             |                   |
             v                   v
       Evaluate old         Update state
        prediction               |
             |                   |
             +---------+---------+
                       v
                  Error analysis
                       |
                       v
                Training dataset
                       |
                       v
                Candidate model
                       |
                       v
             Walk-forward testing
                       |
                +------+------+
                |             |
             better        worse
                |             |
                v             v
            promote         reject
```

---

# 7. Post-match learning

After every match the pipeline should collect:

### Match result

- winner/result;
- score;
- venue;
- match conditions;
- toss where relevant;
- starting lineup;
- substitutions;
- major events.

### Team information

- updated rating;
- recent-form window;
- attack/defence or batting/bowling state;
- performance by venue/context;
- rest period;
- tactical changes where measurable.

### Player information

- minutes/overs;
- runs/goals;
- wickets/assists;
- shots/xG/xA;
- role;
- starting/substitution status;
- recent rolling statistics;
- availability.

### Web intelligence

Search for relevant changes such as:

- injury;
- suspension;
- selection;
- lineup announcements;
- manager/coach changes;
- tactical changes;
- player transfers;
- venue/weather information;
- credible post-match reports.

The web research output becomes evidence, not an unquestioned fact.

---

# 8. Evidence and source reliability

Every extracted fact should carry provenance.

Conceptual record:

```text
entity_id
attribute
value
source_type
source_name
source_url
published_at
observed_at
confidence
expires_at
conflict_group
```

Source hierarchy should generally favour:

1. official competition/league/team sources;
2. high-quality licensed sports-data providers;
3. reputable sports journalism;
4. secondary sources;
5. social media as discovery/evidence, not automatic truth.

Conflicting claims should remain visible to the validation layer.

Example:

```text
Player X availability

Official club       FIT       confidence 0.96
News source         QUESTION  confidence 0.72
Social post         OUT       confidence 0.31

Resolved state      FIT
```

The resolution policy must be deterministic and auditable.

---

# 9. Self-learning must not cause data leakage

This is one of the highest-priority engineering requirements.

At prediction time, the model can only see information that was genuinely available at that timestamp.

For example, when evaluating a prediction made on Monday, the training pipeline must not accidentally include a Tuesday article or final lineup.

Required controls:

- event timestamps;
- feature availability timestamps;
- immutable prediction snapshots;
- temporal train/validation/test splits;
- walk-forward backtesting;
- no random shuffling across time for primary evaluation;
- explicit feature-generation cutoffs;
- late-arriving-data handling;
- prediction freeze records.

---

# 10. Champion/challenger learning

Never replace the live model automatically merely because a new model has been trained.

Maintain:

```text
Champion Model
     |
     +---- production predictions

Challenger Model A
     |
     +---- offline evaluation

Challenger Model B
     |
     +---- offline evaluation
```

Promotion requires statistically meaningful evidence across predefined evaluation windows.

Example policy:

```text
candidate must:

- beat champion on primary Log Loss;
- not materially worsen Brier Score;
- pass calibration thresholds;
- pass data-quality checks;
- pass leakage checks;
- pass minimum sample-size requirements;
- perform acceptably across important segments.
```

If not, reject it.

---

# 11. Model evaluation

## Binary cricket outcome

Use:

### Log Loss

Penalizes confident wrong predictions strongly.

### Brier Score

Measures squared probability error and is useful for calibration-sensitive evaluation.

### Calibration

Group predictions into probability bins.

Example:

```text
Predicted 60–70%
        |
        v
Actual win rate should be approximately 60–70%
```

## Football 1X2

Use:

- multiclass log loss;
- Brier score;
- ranked probability score;
- calibration by outcome;
- accuracy as a secondary metric.

## Player predictions

Use metrics appropriate to the target:

- binary log loss/Brier for threshold events;
- MAE/RMSE for numerical predictions;
- Poisson/deviance-style measures where appropriate;
- calibration curves for probabilities.

---

# 12. Accuracy dashboard

The local application must expose an **Accuracy Lab**.

It should show:

```text
Overall
-----------------------------
Matches evaluated       842
Win accuracy           68.7%
Log Loss                 0.61
Brier Score              0.19
Calibration error        0.04

Last 30 days
-----------------------------
Accuracy                71.2%
Log Loss                 0.57
Brier                    0.17
```

Then segment by:

- sport;
- competition;
- confidence bucket;
- home/away;
- favourite/underdog;
- match type;
- venue;
- model version;
- player availability certainty.

This prevents an attractive aggregate number from hiding weaknesses.

---

# 13. Self-learning dashboard

A dedicated UI should let us watch the system learn during the 2–3 month private period.

## Learning timeline

```text
Oct 28
  |
  +-- Match ingested
  +-- 34 player records updated
  +-- 7 new evidence items
  +-- 3 conflicting claims resolved
  +-- Prediction evaluated
  +-- Error category: lineup uncertainty
  +-- Candidate model trained
  +-- Candidate rejected: calibration worse
  |
Oct 29
  |
  +-- New match
  +-- ...
```

## Model evolution

Show:

- model version;
- training cutoff;
- feature count;
- training sample count;
- validation metrics;
- calibration;
- promotion/rejection decision;
- reason for decision.

The user should be able to see **whether self-learning is genuinely helping** rather than assuming that it is.

---

# 14. Error intelligence

After each completed match:

```text
prediction
    |
    v
actual outcome
    |
    v
error detector
    |
    +--> data error
    +--> lineup error
    +--> injury/availability error
    +--> player over/under-performance
    +--> tactical/context error
    +--> model error
    +--> unusual event
```

Over time, aggregate these categories.

Example insight:

> The model has systematically overestimated Team A when its first-choice goalkeeper is unavailable.

That insight can become a feature candidate and then be tested empirically.

The system should never convert an insight directly into a production feature without validation.

---

# 15. Live prediction

R2 should support live matches after pre-match prediction is stable.

## Cricket

Update after:

- over;
- wicket;
- innings break;
- major partnership;
- chase state.

Potential state variables:

- runs;
- wickets;
- balls remaining;
- required run rate;
- current run rate;
- batter/bowler state;
- venue conditions.

## Football

Update after:

- goal;
- red card;
- substitution;
- penalty;
- major game-state changes;
- time intervals.

The live model should condition on the current game state rather than simply altering the pre-match probability heuristically.

---

# 16. Data architecture

The system should separate raw data from derived data.

```text
Raw ingestion
     |
     v
Immutable raw store
     |
     v
Normalized sports entities
     |
     v
Feature store
     |
     v
Prediction service
```

Core entities:

- Sport;
- Competition;
- Season;
- Team;
- Player;
- Venue;
- Match;
- Lineup;
- Match event;
- Player performance;
- Team rating;
- Player rating;
- Evidence;
- Prediction;
- Prediction snapshot;
- Model version;
- Evaluation result;
- Training run;
- Data-quality result.

---

# 17. Web research architecture

The research agent should run on schedules and event triggers.

### Scheduled

- daily team refresh;
- daily player availability refresh;
- pre-match intensive refresh;
- post-match research;
- periodic historical backfill.

### Event-triggered

- match finished;
- lineup announced;
- injury detected;
- major breaking news;
- model prediction materially changes.

Research queries should be narrowly generated.

Example:

```text
"Team A" injury latest
"Team A" expected lineup
"Player X" injury status
"Player X" availability
```

The agent extracts claims and stores evidence rather than storing only a generated summary.

---

# 18. LLM safety and reliability boundary

The LLM may:

- discover sources;
- summarize sources;
- extract structured claims;
- identify possible conflicts;
- explain model output;
- answer natural-language questions.

The LLM must not independently:

- create ground-truth match results;
- override official scores;
- modify model weights;
- silently change feature definitions;
- invent player statistics;
- invent injuries;
- claim a model is more accurate without evaluation.

---

# 19. UI/UX direction

The product should feel like a premium sports intelligence product rather than an ML demo.

## Main flow

```text
Home
  -> Select sport
  -> Select Team A
  -> Select Team B
  -> Match analysis
```

## Match page

Top:

- teams;
- logos;
- match date;
- competition;
- win probabilities;
- confidence/calibration indicator.

Middle:

- prediction factors;
- team comparison;
- recent form;
- expected lineup;
- player forecasts.

Lower:

- score distribution;
- model explanation;
- prediction movement;
- latest intelligence;
- source evidence.

## Prediction movement

If the prediction changes:

```text
58% -> 64%

Reasons:
+ confirmed lineup
+ player form update
+ opponent injury
- venue adjustment
```

This is a key transparency feature.

---

# 20. Two-month local observation plan

The application should run continuously on a local machine/server.

## Month 1 — Baseline

Goals:

- establish data ingestion;
- collect predictions before matches;
- avoid changing the model too frequently;
- build a reliable baseline;
- verify all timestamps;
- validate live data;
- identify data-quality failures.

At the end of month 1 we should know:

- baseline Log Loss;
- Brier Score;
- calibration;
- missing-data rate;
- source reliability;
- player prediction performance.

## Month 2 — Learning

Enable:

- post-match feature updates;
- automated error classification;
- candidate model training;
- champion/challenger evaluation;
- web evidence integration;
- controlled feature experiments.

The key question is:

> Does the system improve on the fixed R1 baseline?

## Month 3 — Stress test

If available, continue into a third month.

Test:

- different competitions;
- unusual matches;
- injuries;
- unexpected lineups;
- underdogs;
- low-data players;
- live prediction;
- model drift.

Only after this should public release be considered.

---

# 21. Experiment protocol

To prove that self-learning works, maintain two tracks.

## Frozen baseline

The R1 champion remains unchanged.

## Adaptive model

The R2 pipeline updates its features/model according to the promotion policy.

Every future match is evaluated against both.

```text
                   Same future matches
                           |
                 +---------+---------+
                 |                   |
                 v                   v
             R1 frozen           R2 adaptive
                 |                   |
                 +---------+---------+
                           v
                     Compare metrics
```

If R2 does not consistently beat R1, we do not claim that self-learning works.

This is one of the most important experiments in the project.

---

# 22. Preventing self-learning degradation

The adaptive system must have a safety mechanism.

If a new model causes:

- Log Loss degradation;
- poor calibration;
- unexplained probability shifts;
- data-quality regression;
- source corruption;
- excessive prediction volatility;

then automatically reject or roll back the candidate.

The champion remains active until a challenger passes all gates.

---

# 23. Confidence and uncertainty

Confidence should be based on measurable uncertainty, not an LLM-generated adjective.

Possible inputs:

- model ensemble disagreement;
- data completeness;
- lineup certainty;
- player availability certainty;
- historical sample size;
- distribution shift;
- feature freshness.

Example:

```text
Win probability: 64%

Prediction confidence: Moderate

Reason:
Expected lineup is uncertain and the model has limited
historical evidence for this matchup context.
```

---

# 24. Technology direction

Recommended initial stack:

### Backend

- Python;
- FastAPI;
- Pydantic;
- PostgreSQL;
- SQLAlchemy/SQLModel;
- background workers;
- Redis where queue/cache requirements justify it.

### ML

- pandas/polars;
- NumPy;
- scikit-learn;
- XGBoost/LightGBM where appropriate;
- SciPy/statsmodels for statistical models;
- MLflow or an equivalent experiment/model registry.

### Frontend

- Next.js;
- TypeScript;
- Tailwind CSS;
- a component system;
- Recharts/Plotly or equivalent visualization tooling.

### Data

Use licensed sports APIs for production-quality live data where required. Open datasets are excellent for research and historical backtesting, but licensing and redistribution rules must be checked before public use.

### Research/AI

- search/retrieval layer;
- LLM extraction layer;
- evidence store;
- deterministic validation rules;
- structured knowledge layer.

### Operations

- Docker;
- scheduled jobs;
- structured logs;
- Prometheus/Grafana or a lightweight local monitoring alternative;
- model/data-quality dashboards.

---

# 25. Data-source strategy

Use a tiered approach.

## Research/backtesting

Open datasets are preferred where licensing permits.

Examples include Cricsheet for structured cricket ball-by-ball data and StatsBomb Open Data for selected football competitions/events.

## Real-time/local observation

Use a reliable sports-data API/feed capable of supplying:

- fixtures;
- results;
- live scores;
- lineups;
- player statistics;
- match events;
- team/player metadata.

Commercial providers can be evaluated for production, but API terms, rate limits and redistribution rights must be reviewed before public launch.

## Web research

The web layer supplements structured feeds with current contextual information such as injuries, availability and team news.

---

# 26. Accuracy targets

Targets are research gates, not promises of future performance.

The initial goal is not:

> "Achieve 90% accuracy."

That would be misleading for inherently uncertain sports outcomes.

Instead:

### Gate 1

Beat simple baselines on time-held-out data.

### Gate 2

Produce well-calibrated probabilities.

### Gate 3

Demonstrate stable performance on genuinely future matches.

### Gate 4

Show that R2 adaptive learning improves or maintains performance versus frozen R1.

### Gate 5

Show improvements survive multiple time windows and competitions.

---

# 27. Public-release gate

The system should not become publicly available simply because the UI works.

Release only when:

- data ingestion is reliable;
- live data is stable;
- historical backtests pass;
- probability calibration is acceptable;
- prediction snapshots are reproducible;
- self-learning has been experimentally validated;
- rollback works;
- model versions are tracked;
- source provenance is available;
- privacy/security controls are reviewed;
- sports-data licensing is appropriate for intended public use.

---

# 28. First implementation sequence

```text
R1.1  Repository + infrastructure
R1.2  Data ingestion interfaces
R1.3  Historical datasets
R1.4  Cricket baseline
R1.5  Football baseline
R1.6  Player prediction baseline
R1.7  Prediction API
R1.8  Premium prediction UI
R1.9  Prediction snapshots
R1.10 Accuracy Lab

R2.1  Match completion detector
R2.2  Post-match ingestion
R2.3  Evidence store
R2.4  Web research agent
R2.5  Evidence validation
R2.6  Feature refresh
R2.7  Error analysis
R2.8  Candidate training
R2.9  Walk-forward evaluation
R2.10 Champion/challenger
R2.11 Self-learning dashboard
R2.12 Live prediction
R2.13 2–3 month observation report
```

---

# 29. Definition of success

At the end of the private observation period we should be able to demonstrate, with data:

1. how accurate the predictor is;
2. whether probabilities are calibrated;
3. how accurate player predictions are;
4. which data sources improve predictions;
5. which features matter most;
6. where the model fails;
7. whether web research improves predictions;
8. whether automated learning improves R1;
9. how often candidate models are rejected;
10. whether model performance is stable over time.

The most important final chart should look conceptually like:

```text
Performance
   ^
   |
   |                         R2 adaptive
   |                    ____/^^^^^^^^^^^^
   |              _____/
   |         ____/
   |________/____________________________> time
            R1 frozen
```

If R2 does not outperform R1, that is still a successful research result: we have learned that the current learning mechanism is not useful and can investigate why.

---

# 30. Product north star

**Do not build a system that merely produces impressive predictions. Build a system that can prove whether its predictions are improving.**

The 2–3 month local period is therefore not just a beta test. It is a controlled **model-observation laboratory**.

The application, data pipeline, research agent and ML pipeline should all be instrumented from day one so that every prediction becomes an experiment and every completed match becomes new evidence.

# 31. Global scale and high-load architecture (target state)

This is the long-term direction, not a claim that the current FastAPI/PostgreSQL/local-worker implementation can serve billion-user traffic. Treat one billion as a goal for registered accounts. Registered accounts, monthly active users, peak concurrent users, and peak request/event rates are separate capacity variables. Approve workload scenarios and provider contracts before sizing infrastructure. Do not equate one billion accounts with one billion simultaneous sessions.

## 31.1 Quality goals

Measure freshness, correctness, availability and prediction quality separately. A fast response based on stale or corrected-away data is a failure.

Proposed objectives to validate with providers and load tests:
- Match read APIs: 99.95% monthly availability, p95 below 250 ms and p99 below 750 ms at an approved regional workload.
- Live state: publish a valid provider update to subscribed clients within 2 seconds p95 / 5 seconds p99 of our edge receipt, while meeting the provider's own delivery SLA.
- Freshness: every response includes source observed/received times, state as-of time, source identity and a freshness status. Sport-specific stale thresholds suppress or clearly mark live probabilities.
- Correctness: no silent event loss, duplicate application, time-travel feature leakage or untraceable model/data version. Corrections remain auditable.
- Prediction quality: evaluate each sport and prediction type with prospective, time-aware metrics. Availability does not imply predictive accuracy.

These are proposed objectives, not current guarantees. “Real time” can only be measured from provider publication/receipt and our processing; our service cannot make an upstream feed timely or ground truth infallible.

## 31.2 Target topology

~~~text
Clients (web / iOS / Android / desktop)
  -> Anycast CDN / WAF / DDoS controls
  -> global API gateway (auth, quotas, routing)
  -> regional application cells
       -> cached match/read APIs -> regional read models
       -> user APIs             -> user/account stores
       -> live gateway          -> regional WebSocket/SSE fanout
                                      ^
Provider feeds -> isolated adapters -> durable event log
                                      -> validation, ordering, dedupe, correction
                                      -> canonical event store + match-state projector
                                      -> prediction workers -> versioned snapshots
Historical bulk -> object storage -> warehouse/lakehouse -> offline features/training
                                      -> model registry/approval -> regional serving
~~~

Separate the control plane (identity, configuration, sport/provider registry, model approvals) from the data plane (fixtures, events, live state, predictions). Isolate feed ingestion, feature processing, model training, notifications, inference and client fanout so one workload cannot exhaust the others.

## 31.3 Regional cells and data ownership

Scale by cells: each cell has bounded API pools, event-processing capacity, regional caches/read models and explicit data ownership. Route a match to a home region/partition using competition or match identity; keep ordering for that match within one logical partition. Read replicas and edge caches serve global reads. A control plane assigns ownership and records routing epochs so failover cannot create two writers.

Use single-writer ownership per match partition with durable replication and idempotent consumers. Avoid synchronous cross-region writes on the hot path. On regional failover, advance an ownership epoch after fencing the old writer; allow reads to be briefly stale but expose their as-of time. Account writes may have different consistency needs.

Cells grow independently and limit incidents. Do not adopt active-active writes to the same match state until conflict, ordering, failover and correction semantics are proven.

## 31.4 Data and serving planes

- Keep relational transactions for bounded records and registries initially. At scale, partition/shard by stable sport/competition/match or account keys only after measured thresholds.
- Store raw provider payloads and long-retention event history in immutable, encrypted object storage. A durable streaming log supports replay; materialized state/read models serve hot queries.
- Use CQRS for high-volume reads: event writes update versioned match projections; APIs read denormalized projections rather than joining full histories.
- Cache fixtures, public match metadata and latest prediction snapshots regionally. Use short TTLs or event-driven invalidation, include version/freshness metadata, and never serve a cached live probability past its stale threshold.
- Keep user-specific history behind authorization; never share public cache keys with personalized responses.
- Separate offline feature/training pipelines from live inference. Serve immutable, signed/versioned model artifacts; use regional inference pools, bounded concurrency and deterministic fallbacks/abstention.

Adopt Kafka/Pulsar or a managed equivalent, Redis-compatible caching, object storage and a warehouse only when measured throughput, retention, replay or latency justify them. These are target patterns, not current dependencies or prerequisites for private validation.

## 31.5 Realtime client delivery

Clients bootstrap from an authoritative snapshot with a version, then subscribe after that version. Updates carry match ID, partition sequence, source event time, state version, prediction version and freshness. Clients discard older versions, detect gaps, and fetch a new snapshot after reconnect. Bound per-client queues; coalesce replaceable state updates while preserving material score/correction events. Use polling for recovery, not as the primary large-scale fanout mechanism.

Push notifications are best-effort and separate from live state. They are never the record of truth.

## 31.6 Accuracy, corrections and lineage

Every fact and prediction distinguishes:
- valid/event time: when the event happened or fact was true;
- publication/observation time: when the provider/source made it available;
- received/processing time: when our system observed and accepted it.

Retain provider/source identity, source event ID, revision, raw payload hash, schema version, validation result and correction lineage. Resolve conflicts by documented source policy; quarantine unresolved material conflicts. Corrections append a revision and recompute affected projections/predictions without rewriting the historical “what was known at prediction time” snapshot. Train/evaluate against the as-of view available at each forecast time.

If feeds disagree, are delayed, malformed or stale, return a degraded/unknown state with a reason and source timestamps. Never silently blend conflicting scores or label an unverified inference as official.

## 31.7 Security and operations

Use OIDC/OAuth2, short-lived tokens, workload identity, least privilege, per-account/provider quotas, abuse controls, encryption, key rotation and auditable access. Separate personal data from sports event data. Define retention, deletion, residency and provider licensing controls before launch.

Instrument latency, event lag, stale-response rate, correction rate, dropped/duplicate events, queue age, prediction generation, model version, cache hit ratio, saturation, recovery time and cost per active user by region/cell/sport/provider. Provide replay, dead-letter inspection, provider circuit breakers, backpressure, graceful degradation, tested backups and region/cell failover. Assign on-call ownership and incident runbooks before public scale.

## 31.8 Capacity engineering and growth gates

Publish workload scenarios for registered users, DAU/MAU, peak concurrent connections, read QPS, write/event rate, fanout recipients per match, payload sizes, retention, regions and provider quotas. Load-test hot matches and correlated spikes, not just uniform traffic. Measure p50/p95/p99 latency, error rate, queue lag, recovery and cost at each tier.

Scale in stages: local validation; production-like single-region pilot; multi-cell regional deployment; multi-region failover; large-scale fanout/capacity exercises. Add partitioning, caches, replicas, streaming and regional expansion behind measured migration and rollback plans. A billion-account goal is an architecture direction; capacity is accepted only for a measured workload envelope.

# 32. Scale readiness and release boundary

The immediate objective remains private real-world validation for 2–3 months. Do not build a multi-region billion-user stack before prediction and data quality are measurable. Preserve immutable provenance, event contracts, freshness semantics, idempotency, load isolation and versioned snapshots so scaling does not change prediction meaning.

Before public release, pass the existing data, prediction, live, learning, product, platform, security/reliability and private-observation gates in the product backlog. Before claiming high-load readiness, also approve workload scenarios, provider SLAs/licensing, SLOs, load/soak results, regional failover, cost envelope and operational ownership.

# 33. Contemporary product benchmark and capability requirements (reviewed 2026-12-13)

This is a representative global scan, not an exhaustive catalogue or a claim that all competitors offer every feature in every region/competition. Rights, feeds, subscription tiers and sport coverage vary. The benchmark is used to shape product requirements; it does not authorize copying proprietary data, ratings, text, models or UI.

| Product category / representative platforms | Publicly described capabilities | Design implication |
|---|---|---|
| Global live-score and fan platforms: [Sofascore](https://corporate.sofascore.com/about), [Flashscore](https://www.flashscore.com/faq/information/) | Broad sports/tournament coverage; live scores, fixtures, tables, match/player stats, favorite teams/players, personalized alerts; selected products add player ratings, heatmaps/shotmaps, momentum, live commentary, news/video and community features. Sofascore describes 20+ sports and 20,000+ tournaments; Flashscore describes 35+ sports and localized content. | Multi-sport and competition browsing, personalized notification controls, fast live match centre, player/team profiles and visual match context are baseline fan expectations. Coverage labels and source freshness must be honest. |
| Cricket specialists: [Cricbuzz](https://m.cricbuzz.com/mobileapps), [ESPNcricinfo](https://espnpressroom.com/press-release/espncricinfo-raises-game-relaunched-website-app/) | Ball-by-ball scores and commentary, full scorecards, schedules, player profiles, rankings/records, tournament coverage, news/editorial, video and alerts. | Cricket needs innings/over/delivery-native data, scorecard reconstruction, tournament context and a readable ball timeline; generic event cards are inadequate. |
| Data/analytics and model providers: [Opta Predictions](https://www.statsperform.com/products/opta-predictions/), [Sportradar](https://docs.sportradar.com/resources/sports-data-api), [Sportmonks predictions](https://www.sportmonks.com/football-api/football-predictions-api/) | Licensed live and historical feeds, player/team statistics, live win probabilities, match/season/tournament outcomes, player predictions, score/next-event projections, momentum, model history and performance measures. Product scope depends on sport and entitlement. | Treat data licensing, provider SLAs, coverage, corrections, model transparency and prediction history as first-class dependencies. Build a provider-neutral ingestion boundary; do not assume one provider covers every sport/competition. |
| Prediction-led products: [sport.dev](https://sport.dev/), [Statz projections](https://statz.ai/projections), [TuringStats](https://apps.apple.com/us/app/turingstats-ai-sports-picks/id6765695605) | Some products publish scored prediction histories, team/player ratings, probabilities, score projections, player-stat/fantasy projections, league-table projections, per-model rationales, consensus/dissent and accuracy leaderboards. Their coverage and refresh cadence differ. | Publish immutable forecast vintages and graded outcomes. Show calibration and model disagreement, not just a winner pick. Separate genuine model predictions from LLM-generated commentary. |

## 33.1 Product capability set

The long-term product should include the capability families below, gated by data rights and evidence. This is a product scope map, not a promise that all features ship in R1.

1. **Discover and follow:** global sports/competition/season catalog, fixture calendar by local time, search, favorite sports/teams/players/matches, standings, form, schedule, roster, player/team profiles, timezone/language/accessibility controls and synchronized preferences.
2. **Follow live:** match centre with authoritative score, sport-native timeline (cricket ball/over/innings; football clock/period/events), lineup/availability, team/player stats, current standings, source freshness, correction notice, reconnect/recovery and configurable alerts.
3. **Understand performance:** historical comparisons, head-to-head, team/player trends, contextual splits by competition/season/venue/role, scorecards, player ratings with methodology, shot/heat/pass maps and momentum only where the underlying licensed data supports them.
4. **Forecast outcomes:** pre-match and live win/draw/loss probabilities, score/run/goal distributions, team-stat ranges, player-outcome distributions, match simulation, tournament/season table paths and qualification/title/relegation probabilities. State the forecast horizon, assumptions and uncertainty.
5. **Investigate and learn:** source-linked research briefings, evidence conflict/freshness view, “what changed and why” forecast movement, prediction ledger, model-by-model comparison, benchmark/baseline comparison, calibration/reliability pages and settled historical results.
6. **Personalize and participate:** watchlists, event/threshold alerts, cross-device state, multi-match live board, optional crowd forecasts/polls and forecast challenges. User/community opinions are not ground truth or model labels.
7. **Explain in natural language:** an assistant that answers questions from retrieved, timestamped evidence and model outputs, links citations, explains disagreement and abstains when data is missing. It must never invent facts or set numeric probabilities.

Use a phased roadmap: validated cricket T20 and one football competition first; expand competitions via configuration/provider qualification; expand sports only when a sport adapter, event schema, model/evaluation plan and sufficient licensed data exist. Do not claim “all sports” based on a generic registry.

## 33.2 Product opportunities to differentiate

These are design proposals, not competitor claims:

- **Forecast audit ledger:** immutable pre-match and live forecast versions, exact data/model cutoff, correction lineage, eventual result and proper scoring metrics.
- **Trust and freshness layer:** per-fact provenance, source agreement, correction history and clear fresh/delayed/stale/conflicted labels.
- **Scenario studio:** compare “confirmed lineup vs uncertain lineup,” “player unavailable,” toss/venue/weather scenarios, or alternate tournament outcomes. Clearly mark scenarios as conditional simulations, not observed facts.
- **Full-match digital replay:** scrub through the match timeline and see how the state and forecast changed at each version; retain what was known at the time.
- **Player participation-aware forecasts:** first estimate probability of starting/playing and expected minutes/overs, then provide conditional and unconditional distributions for player outcomes. Explain role and sample-size uncertainty.
- **Tournament journey simulator:** run reproducible Monte Carlo season paths for title, qualification, playoff and relegation outcomes, with assumptions and draw/source lineage.
- **Personalized multi-sport analyst:** cross-sport watchlists and user-controlled alerts with quiet hours, threshold controls, local language, low-bandwidth mode and accessibility.
- **Model council with a calibrated meta-model:** show independent model opinions and disagreement; combine only after out-of-sample calibration proves that the ensemble adds value. More LLM votes do not constitute more evidence.
- **Coverage-quality map:** show which competitions have live, historical, lineup, player and event-level coverage and report source gaps before users rely on a forecast.
- **Counterfactual impact analysis:** estimate team/player impact under explicit, supported scenarios and ranges; never claim causal certainty from observational data.

## 33.3 Multi-agent research and prediction workflow

Use agents as bounded workers orchestrated by a deterministic workflow, not as a swarm with unrestricted write access.

~~~text
Provider feeds + approved news sources + historical archive
  -> feed/coverage monitor
  -> source discovery and retrieval agents (parallel, cited)
  -> claim extraction agent (structured claims only)
  -> deterministic identity/time/schema checks
  -> conflict and source-quality resolver (quarantine disagreement)
  -> as-of evidence and sports-state snapshot
  -> historical context/feature jobs
  -> team forecast model + player participation/outcome models
  -> calibrated ensemble/gating service
  -> explanation agent (narrates returned outputs, cannot change them)
  -> immutable forecast ledger -> APIs, live views and alerts
  -> verified result -> evaluation, drift checks, candidate training
~~~

Agent roles and boundaries:
- **Coverage/feed agent:** detect missing fixtures, stale cursors, provider outages and source corrections; it may create operational alerts, not fabricate or repair scores.
- **Research agents:** search only approved/licensed sources for team/player availability, lineup, weather and context; return source URL, publisher, published/observed times and evidence spans.
- **Extraction agents:** map claims to typed sport/competition/player entities; uncertain identity or conflicting claims are quarantined.
- **Historical analyst:** query the curated as-of dataset and propose trend summaries/features. Numerical features are recomputed by deterministic feature code; free-form agent claims do not enter training.
- **Forecast orchestrator:** select sport/competition model versions, data cutoffs and horizons; call calibrated team and player models and persist one joined, reproducible result.
- **Explanation agent:** explain already-computed model factors and changes with citations; it cannot alter scores, facts, model weights or probabilities.
- **Evaluation/training jobs:** deterministic pipelines score settled outcomes and train challengers. A human-approved, auditable policy controls any champion promotion.

Never invoke a large language model once per raw delivery/event. Trigger bounded deterministic updates on material state changes, batch research, cache reusable retrieval, enforce per-match concurrency and token/time budgets, and fail closed to the last valid state when agent output is late or invalid.

## 33.4 Forecast surface and time horizons

Predictions are separate by sport, competition, target and horizon:
- **Team/match:** pre-match outcome probabilities; expected score/run/goal distribution; live outcome and remaining-score distributions; match-level team performance ranges.
- **Player:** probability of participating/starting; conditional minutes/overs; outcome distributions such as runs, wickets, goals, assists or shots where licensed data and sample size support them.
- **Competition/season:** simulation-based standings, title/qualification/playoff/relegation probabilities, refreshed as verified results and fixtures change.
- **Timeline:** named forecast cutoffs (for example T-24h, lineup confirmation, start, material live event, periodic live interval, final). Persist every published version and show the exact as-of timestamp.

A model outputs calibrated distributions for its supported target. The API must not turn one point estimate into false precision. For low coverage, unseen competition rules, uncertain lineups or stale live state, return “not enough reliable data” with a reason.

# 34. Design and infrastructure decision register

| Decision | Chosen direction | Why | Trade-off / what remains open |
|---|---|---|---|
| User scale meaning | Treat one billion as registered-account ambition; size DAU, peak concurrency and request/fanout rates independently | Prevents misleading capacity promises | Owner must approve actual workload scenarios |
| Scale-up vs scale-out | Scale vertically first for a measured bottleneck and operational simplicity; use horizontal replicas/cells for sustained throughput and fault isolation | Vertical scaling is efficient early, horizontal scaling provides ceiling/fault-domain growth | Large stateful databases still require partitioning/replicas and tested failover |
| Deployment unit | Bounded regional cells with per-match single-writer ownership | Limits blast radius and preserves match ordering | Adds routing/fencing complexity; multi-region comes after single-region evidence |
| Sport/competition boundary | Shared platform contracts plus sport plugins and a configurable competition/season registry | Supports many tournaments without mixing sport-specific event meaning | Every new sport needs licensed data, schemas, tests, models and evaluation |
| Ingestion semantics | Durable receipt, at-least-once delivery, idempotent effects, immutable raw/event records and explicit correction revisions | Provider retries/corrections make exactly-once delivery an unsafe assumption | Requires replay, dedupe storage and operator tooling |
| Online read model | CQRS projections and short-lived/versioned caches for hot live reads | Avoids expensive history joins and database read contention | Eventual consistency is visible; freshness/version must accompany response |
| Realtime transport | Snapshot plus SSE/WebSocket subscription and cursor recovery; REST for query/control | Efficiently fans out updates while allowing reconnect correctness | Stream gateways and per-connection quotas add operational work |
| Storage | Relational system for transactions/registry; durable log for event replay; object storage for raw history; analytical store for training | Fits transactional, replay, archival and analytical access patterns separately | Broker, DB and warehouse vendors remain benchmark/contract decisions |
| Agent autonomy | Agents gather/structure/evidence/explain; deterministic code and approved ML models own facts, features and probabilities | Keeps outputs reproducible and prevents LLM hallucinations from changing results | Reduces apparent agent freedom; evidence review and model governance remain necessary |
| Forecast compute | Sport-specific calibrated probabilistic models; agents never vote numeric probabilities directly | Sport rules/targets differ and numerical validity needs scored evaluation | Per-sport data/model investment; no universal model shortcut |
| External data | Provider-neutral adapters with explicit source, licensing, latency, correction and coverage contracts | Avoids vendor lock-in and false assumptions of complete coverage | Multi-provider reconciliation costs money and operational effort |
| Observability | Trace request-to-event-to-projection-to-forecast lineage; alert on lag, staleness, correction and quality | Traditional API uptime misses data correctness failures | High-cardinality telemetry needs sampling and cost controls |


# 12. Global market benchmark and feature scope

The dated country and platform scan, feature-to-roadmap mapping, product differentiators, rights gates, and source links are maintained in [`docs/COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md`](COMPETITIVE_LANDSCAPE_AND_FEATURE_CATALOG_2026-12-13.md). It compares representative services across 28+ markets, including global score networks, official federations/leagues, local publishers, broadcasters, and data/prediction vendors. This is a sourced representative scan, not a claim of exhaustive review of every service in every country.

The comparison informs the product design: competition discovery and local coverage; authoritative live state and event timelines; team/player context; calibrated team and player forecasts across pre-match/live/tournament horizons; granular preferences and spoiler-safe alerts; localization; and visible provenance, freshness, uncertainty and forecast history. Rights-bound streaming/audio/highlights, proprietary tracking, paid datasets, and wagering remain gated. Candidate differentiators and rollout order are in the catalog. These capabilities are product scope and roadmap; this documentation does not mean they are already implemented.


## Current cricket feature contract — team-form-v4

Following normalized match metadata migration `0016`, the current default feature set is `team-form-v4`.

For cricket targets with known metadata, v4 restricts historical form to completed matches that match the target's:
- match format (`TEST`, `ODI`, `T20`, `IT20`, `ODM`, `MDM`);
- gender;
- team type (`international` or `club`);
- balls per over (so five-ball and six-ball formats are not mixed).

The feature snapshot also records match format, gender, team type, balls per over, scheduled overs and metadata completeness. Missing source values remain unknown; they are not guessed. If a target lacks one of these fields, v4 filters only on the fields that are known and exposes the missingness in the feature context.

Feature version compatibility is retained:
- `team-form-v1`: 12-dimensional baseline vector.
- `team-form-v2`: 25-dimensional venue/competition contextual vector.
- `team-form-v3`: 42-dimensional evidence-aware vector.
- `team-form-v4`: 58-dimensional evidence-aware vector with cricket metadata features and format-scoped history.

Existing champion models continue to request their stored feature-set version. A v1/v2/v3 champion is not silently evaluated with v4 features. The new default v4 is a candidate feature contract, not proof of predictive improvement. It must still pass chronological backtesting and calibration against the prior champion and simple baselines before promotion.
