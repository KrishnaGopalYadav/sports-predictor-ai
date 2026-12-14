# Prediction model design

**Status:** Private validation; no model is certified for public use.

## 1. Prediction contract

Predictions are probabilities, not guarantees. Every prediction must be reproducible from:
- target match and its sport/competition/season/format metadata;
- explicit prediction timestamp and feature as-of timestamp;
- immutable feature snapshot and source match IDs;
- model name, version and feature-set version;
- calibration parameters and output probabilities;
- data freshness and evidence provenance.

The LLM/research crawler may supply attributable evidence, but it does not generate or directly alter model probabilities or weights.

## 2. Architecture

```text
Licensed provider / historical archive
        -> validation and identity resolution
        -> normalized PostgreSQL records
        -> time-aware feature snapshots
        -> statistical baseline / candidate model
        -> probability calibration
        -> stored prediction and explanation
        -> chronological evaluation
        -> controlled champion promotion
```

## 3. Cricket

### Supported source metadata

The Cricsheet adapter normalizes source-provided:
- format: `TEST`, `ODI`, `T20`, `IT20`, `ODM`, `MDM`;
- gender and team type;
- balls per over and scheduled overs;
- competition and source-provided season;
- start/end dates;
- player registry identities;
- innings and super-over markers.

Unknown values remain null. Do not infer gender, format, team type or schedule details.

### Current feature set

Default feature version: `team-form-v4`.

For cricket, v4 scopes prior completed matches to the target's known format, gender, team type and balls-per-over configuration. This prevents Test/ODI/T20 or five-ball/six-ball histories from being mixed when the target metadata is available. The snapshot includes the match metadata and a completeness indicator.

The feature vector retains the historical versions:
| Version | Dimensions | Contract |
|---|---:|---|
| team-form-v1 | 12 | Basic team form |
| team-form-v2 | 25 | Venue and competition context |
| team-form-v3 | 42 | Evidence-aware context |
| team-form-v4 | 58 | Evidence-aware context plus cricket metadata |

Legacy champions continue to use their stored feature-set version. Never reinterpret a stored model with a newer feature vector.

### Model progression

1. Transparent historical baseline.
2. Format-scoped team strength and rolling form.
3. Logistic/softmax baseline and Elo-like ratings where sample size supports them.
4. Format/competition-aware statistical models.
5. Gradient-boosted or hierarchical models only after chronological validation.
6. Probability calibration and champion/challenger promotion.

Multi-innings and super-over records must remain distinguishable. Abandoned/no-delivery matches are retained as match records but must not be treated as completed scorecards.

## 4. Football

Football historical ingestion currently uses selected StatsBomb Open Data competitions/seasons. Features use completed prior matches, football match statistics, home/away context and verified evidence. This is not comprehensive world-football coverage.

Candidate models:
- Elo/team-strength baseline;
- Poisson/Dixon-Coles goals model;
- home/draw/away softmax classifier;
- expected-goals and scoreline distributions;
- calibrated ensemble only after out-of-sample evidence.

Do not mix missing provider statistics with zero-valued statistics.

## 5. Time and leakage policy

Training simulates the information cutoff available before the target match. Features may only use completed matches scheduled strictly before the feature as-of timestamp and evidence verified/available by that timestamp.

- No random shuffle as the primary evaluation split.
- Preserve publication, observation, verification and expiry timestamps.
- Store source match IDs and feature cutoffs.
- Rebuild snapshots under a new feature-set version when semantics change.
- Do not overwrite old feature snapshots or model artifacts.

## 6. Model lifecycle

A candidate is not automatically production-ready. The lifecycle is:
1. candidate;
2. evaluated;
3. approved;
4. active/champion;
5. retired.

Promotion requires chronological out-of-sample comparison against the current champion and simple baselines, calibration checks, adequate sample size and a rollback path. A newer model must not replace a working champion merely because training completed.
