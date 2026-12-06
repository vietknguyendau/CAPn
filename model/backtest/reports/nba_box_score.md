# NBA backtest

Config nba-1.0, injuries from: box_score. Walk-forward, retrained weekly on earlier games only.

## 2023

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.76 | 14.18 | 0.25 (0.25) | 0.25 (0.25) | – | – |
| season average | 10.21 | 15.10 | 0.2617 (0.25) | 0.2624 (0.25) | -3.5% | -1.3% |
| basic efficiency | 10.22 | 14.75 | 0.2621 (0.25) | 0.2582 (0.25) | -3.1% | -2.2% |
| ridge (as deployed) | 10.26 | 14.80 | 0.2625 (0.25) | 0.2595 (0.25) | -4.9% | -4.0% |
| ridge (tuned) | 10.23 | 14.71 | 0.2624 (0.25) | 0.2574 (0.25) | -5.7% | -0.4% |
| boosted trees | 10.42 | 15.10 | 0.2657 (0.25) | 0.2613 (0.25) | -2.6% | -0.4% |
| ensemble | 10.22 | 14.71 | 0.262 (0.25) | 0.2567 (0.25) | -2.5% | -0.8% |

Closing line on the same 1231 games: margin MAE 9.76, total MAE 14.18.

## 2024

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| season average | 11.09 | 16.38 | – (–) | – (–) | – | – |
| basic efficiency | 11.09 | 15.60 | – (–) | – (–) | – | – |
| ridge (as deployed) | 10.97 | 14.84 | – (–) | – (–) | – | – |
| ridge (tuned) | 10.97 | 15.36 | – (–) | – (–) | – | – |
| boosted trees | 11.18 | 15.46 | – (–) | – (–) | – | – |
| ensemble | 11.02 | 15.32 | – (–) | – (–) | – | – |

## 2025

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| season average | 11.06 | 15.90 | – (–) | – (–) | – | – |
| basic efficiency | 11.00 | 15.09 | – (–) | – (–) | – | – |
| ridge (as deployed) | 10.91 | 15.04 | – (–) | – (–) | – | – |
| ridge (tuned) | 10.92 | 15.10 | – (–) | – (–) | – | – |
| boosted trees | 11.13 | 15.24 | – (–) | – (–) | – | – |
| ensemble | 10.96 | 15.06 | – (–) | – (–) | – | – |

## 2026

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 11.06 | 14.67 | 0.25 (0.25) | 0.2499 (0.2499) | – | – |
| season average | 11.43 | 16.23 | 0.2652 (0.2499) | 0.2759 (0.2499) | -9.3% | -9.6% |
| basic efficiency | 11.36 | 15.69 | 0.2635 (0.2499) | 0.2639 (0.2499) | -9.3% | -5.2% |
| ridge (as deployed) | 11.32 | 15.68 | 0.263 (0.2499) | 0.2641 (0.2499) | -9.3% | -3.4% |
| ridge (tuned) | 11.31 | 15.60 | 0.2626 (0.2499) | 0.2632 (0.2499) | -9.2% | -10.4% |
| boosted trees | 11.42 | 15.68 | 0.2653 (0.2499) | 0.2649 (0.2499) | -8.9% | -5.3% |
| ensemble | 11.31 | 15.54 | 0.2629 (0.2499) | 0.2627 (0.2499) | -8.9% | -8.1% |

Closing line on the same 978 games: margin MAE 11.06, total MAE 14.67.

## 2027

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.67 | 14.30 | 0.2491 (0.2491) | 0.2499 (0.2499) | – | – |
| season average | 11.01 | 15.60 | 0.2558 (0.2491) | 0.2674 (0.2499) | -4.3% | -7.7% |
| basic efficiency | 11.08 | 15.70 | 0.2566 (0.2491) | 0.2719 (0.2499) | -4.4% | -12.0% |
| ridge (as deployed) | 11.06 | 15.16 | 0.2584 (0.2491) | 0.2635 (0.2499) | -5.1% | -7.3% |
| ridge (tuned) | 11.05 | 15.83 | 0.258 (0.2491) | 0.2752 (0.2499) | -3.2% | -14.2% |
| boosted trees | 11.20 | 15.77 | 0.2609 (0.2491) | 0.275 (0.2499) | -7.9% | -15.3% |
| ensemble | 11.07 | 15.71 | 0.2579 (0.2491) | 0.2734 (0.2499) | -6.5% | -15.5% |

Closing line on the same 329 games: margin MAE 10.67, total MAE 14.30.

## all

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.38 | 14.38 | 0.2499 (0.2499) | 0.2499 (0.2499) | – | – |
| season average | 10.95 | 15.89 | 0.2623 (0.2499) | 0.2683 (0.2499) | -5.8% | -5.3% |
| basic efficiency | 10.93 | 15.31 | 0.262 (0.2499) | 0.2622 (0.2499) | -5.6% | -4.7% |
| ridge (as deployed) | 10.88 | 15.09 | 0.2622 (0.2499) | 0.2618 (0.2499) | -6.6% | -4.2% |
| ridge (tuned) | 10.87 | 15.23 | 0.2619 (0.2499) | 0.262 (0.2499) | -6.7% | -6.1% |
| boosted trees | 11.05 | 15.39 | 0.2649 (0.2499) | 0.2645 (0.2499) | -5.7% | -4.2% |
| ensemble | 10.89 | 15.19 | 0.2618 (0.2499) | 0.2612 (0.2499) | -5.5% | -5.5% |

Closing line on the same 2538 games: margin MAE 10.38, total MAE 14.38.

## Feature ablation (tuned ridge; MAE change when the group is removed, + means it helps)

| Group | Per season | Keep |
| --- | --- | --- |
| margin:base | 2023: +0.711, 2024: +1.414, 2025: +1.750, 2026: +1.690, 2027: +1.448 | yes |
| margin:travel | 2023: -0.021, 2024: -0.001, 2025: -0.008, 2026: +0.005, 2027: +0.000 | no |
| margin:players | 2023: -0.038, 2024: +0.045, 2025: +0.043, 2026: +0.040, 2027: -0.019 | yes |
| total:base | 2023: +1.634, 2024: +0.429, 2025: +0.979, 2026: +0.815, 2027: -0.219 | yes |
| total:travel | 2023: -0.038, 2024: +0.002, 2025: +0.004, 2026: +0.071, 2027: -0.066 | yes |
| total:players | 2023: +0.005, 2024: +0.005, 2025: +0.033, 2026: +0.016, 2027: -0.071 | yes |
