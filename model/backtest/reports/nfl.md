# NFL backtest

Config nfl-1.0, injuries from: none. Walk-forward, retrained weekly on earlier games only.

## 2019

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.09 | 10.95 | 0.2494 (0.2494) | 0.2497 (0.2497) | – | – |
| season average | 10.53 | 11.10 | 0.2628 (0.2494) | 0.2536 (0.2497) | -7.2% | +3.6% |
| basic efficiency | 10.49 | 11.06 | 0.2618 (0.2494) | 0.2532 (0.2497) | -10.2% | +4.0% |
| ridge (as deployed) | 10.51 | 11.06 | 0.2625 (0.2494) | 0.2527 (0.2497) | -10.2% | +0.6% |
| ridge (tuned) | 10.50 | 11.06 | 0.2621 (0.2494) | 0.2531 (0.2497) | -10.7% | +3.6% |
| boosted trees | 10.89 | 11.45 | 0.2688 (0.2494) | 0.2597 (0.2497) | -4.3% | -4.4% |
| ensemble | 10.54 | 11.04 | 0.262 (0.2494) | 0.2526 (0.2497) | -7.2% | +1.9% |

Closing line on the same 251 games: margin MAE 10.09, total MAE 10.95.

## 2020

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.79 | 10.30 | 0.2484 (0.2484) | 0.2507 (0.2507) | – | – |
| season average | 10.05 | 10.70 | 0.2524 (0.2484) | 0.2591 (0.2507) | +2.3% | -2.9% |
| basic efficiency | 9.98 | 10.79 | 0.2489 (0.2484) | 0.2608 (0.2507) | +4.1% | -5.6% |
| ridge (as deployed) | 10.01 | 10.58 | 0.2514 (0.2484) | 0.2574 (0.2507) | +6.1% | +0.4% |
| ridge (tuned) | 10.03 | 10.58 | 0.2518 (0.2484) | 0.2576 (0.2507) | +7.3% | +0.0% |
| boosted trees | 10.52 | 10.96 | 0.2659 (0.2484) | 0.2603 (0.2507) | -5.2% | +1.0% |
| ensemble | 10.09 | 10.59 | 0.2539 (0.2484) | 0.2562 (0.2507) | +1.0% | +0.2% |

Closing line on the same 269 games: margin MAE 9.79, total MAE 10.30.

## 2021

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 10.67 | 10.81 | 0.2502 (0.2502) | 0.2486 (0.2486) | – | – |
| season average | 11.20 | 11.14 | 0.2624 (0.2502) | 0.2595 (0.2486) | -14.3% | -2.2% |
| basic efficiency | 11.12 | 11.12 | 0.2601 (0.2502) | 0.26 (0.2486) | +0.8% | -4.1% |
| ridge (as deployed) | 11.17 | 11.10 | 0.2604 (0.2502) | 0.2592 (0.2486) | -11.0% | -4.6% |
| ridge (tuned) | 11.15 | 11.11 | 0.2593 (0.2502) | 0.2596 (0.2486) | -6.6% | -4.6% |
| boosted trees | 11.52 | 11.11 | 0.2691 (0.2502) | 0.2594 (0.2486) | -13.8% | -1.5% |
| ensemble | 11.22 | 11.04 | 0.2616 (0.2502) | 0.2573 (0.2486) | -6.0% | -1.8% |

Closing line on the same 285 games: margin MAE 10.67, total MAE 10.81.

## 2022

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 8.78 | 10.40 | 0.2485 (0.2485) | 0.2499 (0.2499) | – | – |
| season average | 9.15 | 10.85 | 0.2552 (0.2485) | 0.2624 (0.2499) | -0.6% | -11.7% |
| basic efficiency | 8.95 | 11.05 | 0.2498 (0.2485) | 0.2662 (0.2499) | +4.8% | -9.2% |
| ridge (as deployed) | 9.05 | 10.69 | 0.2533 (0.2485) | 0.2585 (0.2499) | +4.3% | -2.2% |
| ridge (tuned) | 9.04 | 10.70 | 0.2532 (0.2485) | 0.2587 (0.2499) | +3.9% | -7.1% |
| boosted trees | 9.47 | 11.04 | 0.2648 (0.2485) | 0.2654 (0.2499) | -7.6% | -3.6% |
| ensemble | 9.09 | 10.84 | 0.2548 (0.2485) | 0.2611 (0.2499) | +0.4% | -5.9% |

Closing line on the same 284 games: margin MAE 8.78, total MAE 10.40.

## 2023

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.98 | 10.17 | 0.2499 (0.2499) | 0.2501 (0.2501) | – | – |
| season average | 10.50 | 10.48 | 0.2637 (0.2499) | 0.2573 (0.2501) | -9.6% | -4.3% |
| basic efficiency | 10.54 | 10.71 | 0.2655 (0.2499) | 0.2651 (0.2501) | -4.0% | -13.5% |
| ridge (as deployed) | 10.48 | 10.48 | 0.2637 (0.2499) | 0.2578 (0.2501) | -10.3% | -2.5% |
| ridge (tuned) | 10.50 | 10.47 | 0.2645 (0.2499) | 0.2574 (0.2501) | -9.8% | -2.9% |
| boosted trees | 10.64 | 10.96 | 0.2709 (0.2499) | 0.273 (0.2501) | -12.1% | -16.0% |
| ensemble | 10.50 | 10.61 | 0.2659 (0.2499) | 0.2634 (0.2501) | -5.3% | -11.7% |

Closing line on the same 285 games: margin MAE 9.98, total MAE 10.17.

## 2024

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.70 | 9.77 | 0.2509 (0.2509) | 0.2498 (0.2498) | – | – |
| season average | 10.19 | 9.94 | 0.257 (0.2509) | 0.2545 (0.2498) | -1.9% | -2.7% |
| basic efficiency | 10.37 | 9.89 | 0.2591 (0.2509) | 0.2528 (0.2498) | +1.0% | +1.4% |
| ridge (as deployed) | 10.19 | 9.97 | 0.2583 (0.2509) | 0.2553 (0.2498) | +0.5% | -5.4% |
| ridge (tuned) | 10.22 | 9.99 | 0.2594 (0.2509) | 0.256 (0.2498) | -1.6% | -3.1% |
| boosted trees | 10.19 | 9.88 | 0.2589 (0.2509) | 0.2517 (0.2498) | +0.5% | +5.2% |
| ensemble | 10.20 | 9.83 | 0.2581 (0.2509) | 0.2517 (0.2498) | -0.2% | +2.4% |

Closing line on the same 285 games: margin MAE 9.70, total MAE 9.77.

## 2025

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.67 | 10.42 | 0.2495 (0.2495) | 0.2502 (0.2502) | – | – |
| season average | 10.17 | 10.73 | 0.2636 (0.2495) | 0.2577 (0.2502) | -4.9% | -2.5% |
| basic efficiency | 10.10 | 10.71 | 0.2608 (0.2495) | 0.2594 (0.2502) | -2.7% | -8.6% |
| ridge (as deployed) | 10.14 | 10.70 | 0.2625 (0.2495) | 0.2586 (0.2502) | -5.7% | -4.6% |
| ridge (tuned) | 10.16 | 10.70 | 0.2628 (0.2495) | 0.258 (0.2502) | -4.0% | -5.3% |
| boosted trees | 10.39 | 10.97 | 0.27 (0.2495) | 0.2678 (0.2502) | -4.3% | -10.2% |
| ensemble | 10.17 | 10.76 | 0.2633 (0.2495) | 0.2602 (0.2502) | -4.1% | -11.4% |

Closing line on the same 285 games: margin MAE 9.67, total MAE 10.42.

## 2026

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.31 | 10.49 | 0.2498 (0.2498) | 0.2501 (0.2501) | – | – |
| season average | 9.80 | 11.38 | 0.2657 (0.2498) | 0.2756 (0.2501) | -13.9% | -17.2% |
| basic efficiency | 9.87 | 11.30 | 0.268 (0.2498) | 0.2716 (0.2501) | -17.5% | -16.0% |
| ridge (as deployed) | 9.76 | 11.20 | 0.2644 (0.2498) | 0.2713 (0.2501) | -14.3% | -18.0% |
| ridge (tuned) | 9.76 | 11.20 | 0.2646 (0.2498) | 0.2711 (0.2501) | -12.5% | -19.5% |
| boosted trees | 10.08 | 11.33 | 0.2736 (0.2498) | 0.2735 (0.2501) | -22.6% | -22.3% |
| ensemble | 9.85 | 11.23 | 0.2678 (0.2498) | 0.2708 (0.2501) | -18.8% | -22.6% |

Closing line on the same 180 games: margin MAE 9.31, total MAE 10.49.

## all

| Model | Margin MAE | Total MAE | Spread Brier (market) | Total Brier (market) | Spread bets EV>0 ROI | Total bets EV>0 ROI |
| --- | --- | --- | --- | --- | --- | --- |
| closing line (market) | 9.77 | 10.40 | 0.2496 (0.2496) | 0.2499 (0.2499) | – | – |
| season average | 10.21 | 10.76 | 0.2601 (0.2496) | 0.2593 (0.2499) | -5.8% | -4.6% |
| basic efficiency | 10.19 | 10.80 | 0.2588 (0.2496) | 0.2608 (0.2499) | -2.1% | -6.2% |
| ridge (as deployed) | 10.18 | 10.70 | 0.2593 (0.2496) | 0.2583 (0.2499) | -4.5% | -3.9% |
| ridge (tuned) | 10.19 | 10.70 | 0.2595 (0.2496) | 0.2584 (0.2499) | -3.6% | -4.2% |
| boosted trees | 10.47 | 10.94 | 0.2674 (0.2496) | 0.2635 (0.2499) | -8.2% | -5.7% |
| ensemble | 10.22 | 10.71 | 0.2606 (0.2496) | 0.2587 (0.2499) | -4.3% | -5.3% |

Closing line on the same 2124 games: margin MAE 9.77, total MAE 10.40.

## Feature ablation (tuned ridge; MAE change when the group is removed, + means it helps)

| Group | Per season | Keep |
| --- | --- | --- |
| margin:epa | 2019: +0.002, 2020: -0.025, 2021: -0.020, 2022: -0.006, 2023: -0.005, 2024: +0.000, 2025: +0.000, 2026: +0.014 | no |
| margin:success | 2019: +0.041, 2020: +0.024, 2021: +0.035, 2022: +0.090, 2023: -0.020, 2024: +0.018, 2025: +0.000, 2026: -0.002 | yes |
| margin:points | 2019: +0.059, 2020: -0.049, 2021: +0.053, 2022: -0.087, 2023: +0.035, 2024: +0.175, 2025: -0.061, 2026: +0.016 | yes |
| margin:home_rest | 2019: -0.004, 2020: +0.023, 2021: -0.023, 2022: -0.010, 2023: +0.012, 2024: -0.030, 2025: -0.010, 2026: +0.050 | no |
| total:epa | 2019: +0.000, 2020: +0.035, 2021: -0.054, 2022: -0.003, 2023: -0.034, 2024: +0.015, 2025: +0.004, 2026: +0.127 | no |
| total:pace | 2019: +0.005, 2020: -0.002, 2021: +0.004, 2022: -0.014, 2023: -0.005, 2024: -0.027, 2025: +0.003, 2026: +0.000 | no |
| total:points | 2019: -0.053, 2020: +0.132, 2021: -0.061, 2022: +0.257, 2023: +0.187, 2024: -0.082, 2025: +0.037, 2026: -0.005 | no |
| total:dome | 2019: +0.002, 2020: +0.079, 2021: +0.061, 2022: +0.166, 2023: +0.005, 2024: -0.025, 2025: -0.030, 2026: +0.112 | yes |
