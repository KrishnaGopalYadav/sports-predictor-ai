# Model evaluation and promotion policy

**Status:** Evaluation framework is under development. No real-world prediction-quality claim is certified by the current CI suite.

## 1. Required metrics

| Task | Primary metrics | Supporting metrics |
|---|---|---|
| Cricket winner | Log loss, Brier score, calibration | Accuracy, performance by format/gender/competition |
| Football 1X2 | Multiclass log loss, ranked probability score, Brier score | Accuracy, per-class precision/recall, calibration |
| Football goals/scoreline | Poisson deviance, log likelihood, calibration | MAE/RMSE for goals, scoreline coverage |
| Player outcomes | Log loss/Brier for event probabilities | Calibration by role, minutes/overs and competition |
| Live predictions | Time-sliced log loss/Brier and calibration | Performance by match state and prediction horizon |

Accuracy alone is insufficient. Every probability model must be compared with meaningful baselines.

## 2. Chronological evaluation

Use a time-ordered train, calibration and holdout split. Keep all observations from a match within one partition. Do not shuffle across time for primary evaluation.

For each evaluation run, record:
- dataset snapshot/hash and date range;
- sport, competition, season, format and gender scope;
- training/calibration/holdout match IDs and cutoffs;
- feature-set version and model version;
- calibration method/temperature;
- metrics and confidence intervals;
- data exclusions, missingness and provider provenance.

A prediction feature must use only records available before its simulated prediction timestamp. The feature builder enforces a strict completed-match cutoff and records source match IDs.

## 3. Required slices

Report metrics by:
- sport;
- cricket format, gender, team type and balls-per-over;
- competition and season;
- home/away or innings/chase context where relevant;
- prediction horizon;
- probability/confidence bucket;
- data completeness and source freshness.

Do not publish a slice with too few observations as a reliable performance claim. Show sample counts and uncertainty.

## 4. Calibration

For each model, include reliability/calibration tables or plots, Brier score and log loss. Calibration must be fitted on a dedicated chronological calibration window, not on the final holdout. Re-check calibration by sport and major format/competition slices.

## 5. Champion/challenger gate

A candidate may be promoted only when:
1. the evaluation dataset and feature cutoff are reproducible;
2. it beats or is acceptably non-inferior to the current champion and simple baseline on predeclared primary metrics;
3. calibration is acceptable overall and not materially degraded in supported slices;
4. sample sizes are adequate;
5. data quality and leakage checks pass;
6. rollback to the prior champion is available.

Promotion thresholds must be declared before examining the final holdout. Do not tune thresholds on the holdout.

## 6. Current evidence and limitations

The current CI suite validates code paths, chronological partition separation, feature snapshot reproducibility, model vector compatibility and calibration parameter bounds using synthetic fixtures. It does **not** establish real cricket or football predictive skill.

The Cricsheet all-match ingestion path and format-aware feature set are implemented, but the full published archive has not yet been ingested into the owner's populated database in this session. Football historical coverage remains limited to selected StatsBomb Open Data competitions/seasons. Real provider freshness, prospective live-feed coverage and prospective prediction quality remain unverified.

Before any public release, run chronological backtests on verified real datasets, report all required metrics and slices, then conduct a private prospective observation period. Do not present experimental probabilities as certified performance.
