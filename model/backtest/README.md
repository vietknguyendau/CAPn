# Backtests

One walk-forward harness for both sports. Every model is retrained each week on games before that week,
predicts the week, and is graded against DraftKings (NBA) or nflverse (NFL) closing lines it never saw.

```
python model/backtest/run.py nba --injuries official_report     # leak-free: league's pre-game injury reports
python model/backtest/run.py nba --injuries box_score           # old method (who actually sat), for comparison
python model/backtest/run.py nfl
python -m pytest model/backtest -q
```

Models: closing line (market), season average, basic efficiency, ridge as deployed, ridge with a tuned
penalty, gradient-boosted trees, and an ensemble. Reports: average error, root-mean-square error, Brier score,
log loss, calibration, flat-bet ROI at real closing prices after vig, maximum drawdown, bootstrap confidence
intervals, and feature ablation. The weekly "Backtest" workflow refreshes reports on the `backtest-reports`
release; the files in `reports/` are the Phase A baseline (Dec 6, 2026).

Guards against hindsight: features use only earlier games; closing lines are used only for grading; injury
statuses come from reports published at least 60 minutes before tip-off (`--injuries official_report`);
player replacement level is measured on the previous season; totals recentering uses earlier dates only.
Historical NBA lines are missing for 2023-24 and 2024-25, so those seasons report errors but not betting results.
