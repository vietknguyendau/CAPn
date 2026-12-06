# NBA backtest

Config nba-1.0, injuries from: official_report. Walk-forward, retrained weekly on earlier games only.

## 2023

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.76 | 14.18 | 0.25 (0.25) | 0.25 (0.25) | – | – |
| season average | 10.21 | 15.10 | 0.2617 (0.25) | 0.2624 (0.25) | -3.5% | -1.3% |
| basic efficiency | 10.22 | 14.75 | 0.2621 (0.25) | 0.2582 (0.25) | -3.1% | -2.2% |
| ridge (as deployed) | 10.24 | 14.84 | 0.2625 (0.25) | 0.2601 (0.25) | -4.5% | -4.9% |
| ridge (tuned) | 10.22 | 14.76 | 0.2623 (0.25) | 0.2581 (0.25) | -5.1% | -2.1% |
| boosted trees | 10.49 | 15.12 | 0.267 (0.25) | 0.2612 (0.25) | -5.5% | +0.2% |
| ensemble | 10.23 | 14.73 | 0.2624 (0.25) | 0.257 (0.25) | -3.0% | -1.9% |

Closing line on the same 1231 games: margin MAE 9.76, total MAE 14.18.

## 2024

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| season average | 11.09 | 16.38 | – (–) | – (–) | – | – |
| basic efficiency | 11.09 | 15.60 | – (–) | – (–) | – | – |
| ridge (as deployed) | 11.01 | 14.78 | – (–) | – (–) | – | – |
| ridge (tuned) | 11.01 | 15.33 | – (–) | – (–) | – | – |
| boosted trees | 11.22 | 15.50 | – (–) | – (–) | – | – |
| ensemble | 11.05 | 15.32 | – (–) | – (–) | – | – |

## 2025

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| season average | 11.06 | 15.90 | – (–) | – (–) | – | – |
| basic efficiency | 11.00 | 15.09 | – (–) | – (–) | – | – |
| ridge (as deployed) | 10.94 | 15.10 | – (–) | – (–) | – | – |
| ridge (tuned) | 10.95 | 15.15 | – (–) | – (–) | – | – |
| boosted trees | 11.18 | 15.33 | – (–) | – (–) | – | – |
| ensemble | 10.99 | 15.10 | – (–) | – (–) | – | – |

## 2026

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 11.06 | 14.67 | 0.25 (0.25) | 0.2499 (0.2499) | – | – |
| season average | 11.43 | 16.23 | 0.2652 (0.2499) | 0.2759 (0.2499) | -9.3% | -9.6% |
| basic efficiency | 11.36 | 15.69 | 0.2635 (0.2499) | 0.2639 (0.2499) | -9.3% | -5.2% |
| ridge (as deployed) | 11.36 | 15.69 | 0.2648 (0.2499) | 0.2635 (0.2499) | -10.2% | -4.3% |
| ridge (tuned) | 11.36 | 15.59 | 0.2645 (0.2499) | 0.2622 (0.2499) | -10.3% | -7.4% |
| boosted trees | 11.43 | 15.68 | 0.2662 (0.2499) | 0.2649 (0.2499) | -8.2% | -4.4% |
| ensemble | 11.35 | 15.55 | 0.264 (0.2499) | 0.2625 (0.2499) | -11.4% | -5.4% |

Closing line on the same 978 games: margin MAE 11.06, total MAE 14.67.

## 2027

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.67 | 14.30 | 0.2491 (0.2491) | 0.2499 (0.2499) | – | – |
| season average | 11.01 | 15.60 | 0.2558 (0.2491) | 0.2674 (0.2499) | -4.3% | -7.7% |
| basic efficiency | 11.08 | 15.70 | 0.2566 (0.2491) | 0.2719 (0.2499) | -4.4% | -12.0% |
| ridge (as deployed) | 11.06 | 15.12 | 0.2581 (0.2491) | 0.2623 (0.2499) | -5.4% | -6.9% |
| ridge (tuned) | 11.06 | 15.74 | 0.2577 (0.2491) | 0.273 (0.2499) | -4.3% | -15.5% |
| boosted trees | 11.19 | 15.78 | 0.2602 (0.2491) | 0.2751 (0.2499) | -2.9% | -14.4% |
| ensemble | 11.07 | 15.68 | 0.2576 (0.2491) | 0.2727 (0.2499) | -6.1% | -13.9% |

Closing line on the same 329 games: margin MAE 10.67, total MAE 14.30.

## all

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.38 | 14.38 | 0.2499 (0.2499) | 0.2499 (0.2499) | – | – |
| season average | 10.95 | 15.89 | 0.2623 (0.2499) | 0.2683 (0.2499) | -5.8% | -5.3% |
| basic efficiency | 10.93 | 15.31 | 0.262 (0.2499) | 0.2622 (0.2499) | -5.6% | -4.7% |
| ridge (as deployed) | 10.90 | 15.10 | 0.2628 (0.2499) | 0.2617 (0.2499) | -6.8% | -4.9% |
| ridge (tuned) | 10.90 | 15.24 | 0.2625 (0.2499) | 0.2616 (0.2499) | -7.0% | -5.9% |
| boosted trees | 11.09 | 15.43 | 0.2658 (0.2499) | 0.2645 (0.2499) | -6.2% | -3.4% |
| ensemble | 10.92 | 15.21 | 0.2624 (0.2499) | 0.2612 (0.2499) | -6.6% | -4.8% |

Closing line on the same 2538 games: margin MAE 10.38, total MAE 14.38.

## Feature ablation (tuned ridge; MAE change when the group is removed, + means it helps)

| Group | Per season | Keep |
| --- | --- | --- |
| margin:base | 2023: +0.711, 2024: +1.424, 2025: +1.753, 2026: +1.711, 2027: +1.422 | yes |
| margin:travel | 2023: -0.022, 2024: -0.023, 2025: -0.008, 2026: -0.001, 2027: +0.002 | no |
| margin:players | 2023: -0.026, 2024: -0.020, 2025: +0.009, 2026: -0.011, 2027: -0.022 | no |
| total:base | 2023: +1.556, 2024: +0.342, 2025: +0.998, 2026: +0.749, 2027: -0.195 | yes |
| total:travel | 2023: -0.044, 2024: +0.002, 2025: +0.004, 2026: +0.069, 2027: -0.063 | yes |
| total:players | 2023: -0.055, 2024: +0.008, 2025: -0.031, 2026: +0.006, 2027: +0.016 | yes |
