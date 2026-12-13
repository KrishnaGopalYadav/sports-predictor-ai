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
