"""
Phase C: choose NBA inputs out of sample.

Selection uses only 2022-23, 2023-24 and 2024-25 (each predicted by a model trained on earlier seasons).
A group of inputs is added only if it lowers the average miss in at least 2 of those 3 seasons and on
average. The chosen model is then compared with today's model on 2025-26 and 2026-27, which the
selection never saw, including Brier score and log loss against the closing line.

  python model/backtest/select_nba.py [out.json]
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import data as D  # noqa: E402
import metrics as X  # noqa: E402
import nba_model as M  # noqa: E402

VAL, HOLD = [2023, 2024, 2025], [2026, 2027]

MARGIN_GROUPS = {
    "travel (current)": M.TRAVEL_MARGIN,
    "player injuries (current)": M.PLAYER_MARGIN,
    "last 20 games": ["D_NET_L20"],
    "recency-weighted, 5 games": ["D_NET_EW5"],
    "recency-weighted, 10 games": ["D_NET_EW10"],
    "recency-weighted, 20 games": ["D_NET_EW20"],
    "strength of schedule": ["D_SOS"],
    "garbage-time-filtered margin": ["D_CLEAN_SZN", "D_CLEAN_L10"],
}
TOTAL_GROUPS = {
    "altitude (current)": M.TRAVEL_TOTAL,
    "player injuries (current)": M.PLAYER_TOTAL,
    "last 20 games pace": ["PACE_L20_H", "PACE_L20_A"],
    "recency-weighted pace and ratings, 10": ["PACE_EW10_H", "PACE_EW10_A", "ORTG_EW10_H", "DRTG_EW10_H", "ORTG_EW10_A", "DRTG_EW10_A"],
    "recency-weighted pace and ratings, 20": ["PACE_EW20_H", "PACE_EW20_A", "ORTG_EW20_H", "DRTG_EW20_H", "ORTG_EW20_A", "DRTG_EW20_A"],
    "three-point rate": ["S_PAR3_SZN"],
    "shots at the rim": ["S_RIM_SZN"],
    "transition rate": ["S_TRANS_SZN"],
    "garbage time": ["S_GT_MIN_SZN"],
}
BASE = {"MARGIN": M.BASE_MARGIN, "TOTAL": M.BASE_TOTAL}
CURRENT = {"MARGIN": M.MARGIN_FEATS, "TOTAL": M.TOTAL_FEATS}


def season_preds(df, feats, target, seasons):
    """Train on all seasons before S, predict S (with the deployed model's totals recentering)."""
    out = []
    for S in seasons:
        tr, te = df[df.season < S], df[df.season == S]
        m = Ridge(alpha=M.CFG["ridge_alpha"]).fit(tr[feats], tr[target])
        p = m.predict(te[feats])
        if target == "TOTAL":            # recenter on the previous 60 games' misses, as deployed
            allp = m.predict(df[feats])
            err = pd.Series(df.TOTAL.to_numpy() - allp, index=df.index)
            shift = err.shift(1).rolling(M.TOTAL_RECENTER, min_periods=30).mean().fillna(0)
            p = p + shift.loc[te.index].to_numpy()
        out.append(pd.DataFrame({"season": S, "pred": p, "actual": te[target].to_numpy()}, index=te.index))
    return pd.concat(out)


def mae_by_season(pr):
    return {int(s): float(np.mean(np.abs(g.pred - g.actual))) for s, g in pr.groupby("season")}


def select(df, target, groups):
    chosen, log = list(BASE[target]), []
    base = mae_by_season(season_preds(df, chosen, target, VAL))
    remaining = dict(groups)
    while remaining:
        trials = {}
        for name, cols in remaining.items():
            m = mae_by_season(season_preds(df, chosen + cols, target, VAL))
            d = {s: m[s] - base[s] for s in VAL}
            trials[name] = (np.mean(list(d.values())), sum(v < 0 for v in d.values()), d, m)
        name, (mean_d, wins, d, m) = min(trials.items(), key=lambda kv: kv[1][0])
        if mean_d < 0 and wins >= 2:
            chosen += remaining.pop(name)
            base = m
            log.append({"added": name, "mae_change_by_season": {k: round(v, 4) for k, v in d.items()}})
        else:
            log.append({"stopped": "no remaining group helps in 2 of 3 seasons",
                        "best_remaining": name, "its_change": {k: round(v, 4) for k, v in d.items()}})
            break
    # drop-one check on the chosen set
    for name, cols in list(groups.items()):
        if all(c in chosen for c in cols):
            m = mae_by_season(season_preds(df, [c for c in chosen if c not in cols], target, VAL))
            d = {s: m[s] - base[s] for s in VAL}
            log.append({"drop_check": name, "mae_change_if_removed": {k: round(v, 4) for k, v in d.items()}})
    return chosen, log


def holdout(df, feats, target):
    """Chosen vs current on held-out seasons: error, and Brier/log loss vs the closing line."""
    res = {}
    for label, fs in (("current", CURRENT[target]), ("chosen", feats)):
        pr = season_preds(df, fs, target, VAL + HOLD)
        tr_sd = float(np.std(pr[pr.season.isin(VAL)].pred - pr[pr.season.isin(VAL)].actual))   # spread from validation
        h = pr[pr.season.isin(HOLD)].join(df[["home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"]])
        r = {"mae": {int(s): round(float(np.mean(np.abs(g.pred - g.actual))), 3) for s, g in h.groupby("season")}}
        if target == "MARGIN":
            h = h[h.home_spread.notna()]
            p = X.norm_cdf((h.pred + h.home_spread) / tr_sd)
            c = h.actual + h.home_spread
            pm = [X.no_vig(a, b) if a == a and b == b else 0.5 for a, b in zip(h.price_home, h.price_away)]
        else:
            h = h[h.total_line.notna()]
            p = X.norm_cdf((h.pred - h.total_line) / tr_sd)
            c = h.actual - h.total_line
            pm = [X.no_vig(a, b) if a == a and b == b else 0.5 for a, b in zip(h.price_over, h.price_under)]
        dec = c != 0
        y = (c[dec] > 0).astype(float)
        r.update({"games_with_lines": int(dec.sum()), "brier": round(X.brier(p[dec.to_numpy()], y), 5),
                  "log_loss": round(X.log_loss(p[dec.to_numpy()], y), 5),
                  "brier_market": round(X.brier(np.array(pm)[dec.to_numpy()], y), 5)})
        res[label] = r
    return res


def main():
    extra = sorted({c for g in list(MARGIN_GROUPS.values()) + list(TOTAL_GROUPS.values()) for c in g})
    df, meta = D.nba_data(list(range(2021, 2028)), injury_source="official_report", extra=extra, with_pbp=True)
    df = df.reset_index(drop=True)
    report = {}
    for target, groups in (("MARGIN", MARGIN_GROUPS), ("TOTAL", TOTAL_GROUPS)):
        chosen, log = select(df, target, groups)
        report[target] = {"chosen": chosen, "steps": log, "holdout": holdout(df, chosen, target)}
        print(target, json.dumps(report[target], indent=1), flush=True)
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "reports", "nba_selection.json")
    json.dump(report, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
