"""
Choose NCAAF, NCAAB or NHL model inputs out of sample, then judge them on held-out seasons against the market.

  python model/backtest/select_sport.py ncaaf [out.json]
  python model/backtest/select_sport.py nhl [out.json]

Same protocol as select_nba.py: each season is predicted by a model trained only on earlier seasons.
A group of inputs is added only if it lowers the average miss in at least 2 of 3 selection seasons and on
average. The chosen model is then scored on held-out seasons: error, and Brier score / log loss against
closing prices (spread or puck line, totals, and for NHL the moneyline), plus flat-bet results.
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import metrics as X  # noqa: E402

ESPN_TO_NHL = {"TB": "TBL", "NJ": "NJD", "SJ": "SJS", "LA": "LAK", "UTAH": "UTA", "MON": "MTL", "WAS": "WSH",
               "VGS": "VGK", "NAS": "NSH", "CLB": "CBJ", "CAL": "CGY", "WIN": "WPG", "PHO": "ARI", "ARIZ": "ARI"}

SPEC = {
    "ncaaf": {
        "seasons": list(range(2018, 2027)), "val": [2022, 2023, 2024], "hold": [2025, 2026],
        "base": {"MARGIN": ["D_PTS", "HOME"], "TOTAL": ["S_PTS"]},
        "groups": {
            "MARGIN": {"EPA per play": ["D_EPA"], "success rate": ["D_SR"], "talent, early season": ["D_TALENT_EARLY"],
                       "talent, all season": ["D_TALENT"], "returning production, early": ["D_RET_EARLY"], "rest and byes": ["D_REST"]},
            "TOTAL": {"pace (plays)": ["S_PLAYS"], "EPA per play": ["S_EPA"], "success rate": ["S_SR"]}},
    },
    "ncaab": {
        "seasons": list(range(2022, 2028)), "val": [2023, 2024, 2025], "hold": [2026, 2027],
        "base": {"MARGIN": ["XM", "HOME"], "TOTAL": ["XT"]},
        "groups": {
            "MARGIN": {"recency-weighted ratings": ["XM_EW"], "shooting (eFG)": ["D_EFG"], "turnovers": ["D_TOV"],
                       "offensive rebounding": ["D_ORB"], "free throws": ["D_FTR"], "rest": ["D_REST"]},
            "TOTAL": {"recency-weighted ratings": ["XT_EW"], "pace (possessions)": ["POSS"]}},
    },
    "nhl": {
        "seasons": list(range(2022, 2028)), "val": [2023, 2024, 2025], "hold": [2026, 2027],
        "base": {"MARGIN": ["D_XGPCT_SZN"], "TOTAL": ["S_XGF_SZN", "S_XGA_SZN"]},
        "groups": {
            "MARGIN": {"recency-weighted xG share": ["D_XGPCT_EW"], "shot-attempt share (Corsi)": ["D_CFPCT_SZN"],
                       "goal share": ["D_GFPCT_SZN"], "goaltending (GSAx)": ["D_GSAX_SZN"],
                       "special teams": ["D_PPXG_SZN", "D_PKXGA_SZN"], "rest and back-to-backs": ["D_B2B", "D_REST"]},
            "TOTAL": {"actual goals": ["S_GF_SZN", "S_GA_SZN"], "goaltending (GSAx)": ["S_GSAX_SZN"],
                      "special teams": ["S_PPXG_SZN", "S_PKXGA_SZN"], "recency-weighted xG": ["S_XGF_EW", "S_XGA_EW"],
                      "back-to-backs": ["S_B2B"]}},
    },
}


def data(sport):
    spec = SPEC[sport]
    if sport in ("ncaaf", "ncaab"):
        M = __import__(f"{sport}_model")
        df = M.build_features(spec["seasons"])
        lines = M.closing_lines(spec["seasons"])
        df = df.merge(lines, on="game_id", how="left")
    else:
        import nhl_model as M
        df = M.build_features(spec["seasons"])
        L = M.closing_lines(spec["seasons"])
        if len(L):
            L["home"] = L.home_abbr.map(lambda x: ESPN_TO_NHL.get(x, x))
            L["away"] = L.away_abbr.map(lambda x: ESPN_TO_NHL.get(x, x))
            L = L.rename(columns={"spread": "home_spread", "total": "total_line", "sp_h": "price_home", "sp_a": "price_away",
                                  "ov": "price_over", "un": "price_under"})
            df["dkey"] = df.date.dt.strftime("%Y-%m-%d")
            df = df.merge(L[["date", "home", "away", "home_spread", "total_line", "price_home", "price_away", "price_over",
                             "price_under", "ml_h", "ml_a"]].rename(columns={"date": "dkey"}), on=["dkey", "home", "away"], how="left")
    return df[df.completed].dropna(subset=["MARGIN"]).reset_index(drop=True)


def preds(df, feats, target, seasons):
    out = []
    for S in seasons:
        tr, te = df[df.season < S], df[df.season == S]
        m = Ridge(alpha=1.0).fit(tr[feats], tr[target])
        out.append(pd.DataFrame({"season": S, "pred": m.predict(te[feats]), "actual": te[target].to_numpy()}, index=te.index))
    return pd.concat(out)


def mae(pr):
    return {int(s): float(np.mean(np.abs(g.pred - g.actual))) for s, g in pr.groupby("season")}


def select(df, spec, target):
    chosen, log = list(spec["base"][target]), []
    base = mae(preds(df, chosen, target, spec["val"]))
    remaining = dict(spec["groups"][target])
    while remaining:
        trials = {}
        for name, cols in remaining.items():
            m = mae(preds(df, chosen + cols, target, spec["val"]))
            d = {s: m[s] - base[s] for s in spec["val"]}
            trials[name] = (np.mean(list(d.values())), sum(v < 0 for v in d.values()), d, m)
        name, (mean_d, wins, d, m) = min(trials.items(), key=lambda kv: kv[1][0])
        if mean_d < 0 and wins >= 2:
            chosen += remaining.pop(name)
            base = m
            log.append({"added": name, "mae_change": {k: round(v, 4) for k, v in d.items()}})
        else:
            log.append({"stopped": True, "best_remaining": name, "its_change": {k: round(v, 4) for k, v in d.items()}})
            break
    return chosen, log


def market_scores(df, pr, target, sd, sport):
    """Held-out probability scores against closing prices, and flat bets at those prices when the model has value."""
    h = pr.join(df[["home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"] +
                   (["ml_h", "ml_a"] if "ml_h" in df else [])])
    res = {}
    if target == "MARGIN":
        markets = [("spread", "home_spread", "price_home", "price_away")]
        if "ml_h" in h:
            markets.append(("moneyline", None, "ml_h", "ml_a"))
    else:
        markets = [("total", "total_line", "price_over", "price_under")]
    for name, line_col, pa_col, pb_col in markets:
        x = h.dropna(subset=[pa_col, pb_col] + ([line_col] if line_col else []))
        if not len(x):
            continue
        if name == "moneyline":
            p, c = X.norm_cdf(x.pred / sd), x.actual
        elif target == "MARGIN":
            p, c = X.norm_cdf((x.pred + x[line_col]) / sd), x.actual + x[line_col]
        else:
            p, c = X.norm_cdf((x.pred - x[line_col]) / sd), x.actual - x[line_col]
        p = np.asarray(p, float)
        dec = (c != 0).to_numpy()
        y = (c > 0).to_numpy()[dec].astype(float)
        pm = np.array([X.no_vig(a, b) for a, b in zip(x[pa_col], x[pb_col])])
        ev_a = p * (x[pa_col].map(X.american_to_decimal) - 1) - (1 - p)
        ev_b = (1 - p) * (x[pb_col].map(X.american_to_decimal) - 1) - p
        bet_a = (ev_a > 0) & (ev_a >= ev_b)
        bet = (ev_a > 0) | (ev_b > 0)
        o = np.where(c == 0, 0.5, np.where(bet_a, (c > 0).astype(float), (c < 0).astype(float)))[bet.to_numpy()]
        price = np.where(bet_a, x[pa_col], x[pb_col])[bet.to_numpy()]
        prof = X.bet_results(None, price, o)
        res[name] = {"games": int(dec.sum()), "brier_model": round(X.brier(p[dec], y), 5), "brier_market": round(X.brier(pm[dec], y), 5),
                     "log_loss_model": round(X.log_loss(p[dec], y), 5), "log_loss_market": round(X.log_loss(pm[dec], y), 5),
                     "ev_bets": int(len(prof)), "roi": round(float(prof.mean()), 4) if len(prof) else None,
                     "roi_ci": X.bootstrap_ci(prof) if len(prof) > 1 else [None, None]}
    if target == "MARGIN" and "home_spread" in h:
        x = h.dropna(subset=["home_spread"])
        res["closing_line_mae"] = round(float(np.mean(np.abs(-x.home_spread - x.actual))), 3) if sport in ("ncaaf", "ncaab") else None
        res["model_mae_same_games"] = round(float(np.mean(np.abs(x.pred - x.actual))), 3)
    if target == "TOTAL" and "total_line" in h:
        x = h.dropna(subset=["total_line"])
        res["closing_line_mae"] = round(float(np.mean(np.abs(x.total_line - x.actual))), 3)
        res["model_mae_same_games"] = round(float(np.mean(np.abs(x.pred - x.actual))), 3)
    return res


def main():
    sport = sys.argv[1]
    spec = SPEC[sport]
    df = data(sport)
    report = {"sport": sport, "games": int(len(df)), "selection_seasons": spec["val"], "held_out": spec["hold"]}
    for target in ("MARGIN", "TOTAL"):
        chosen, log = select(df, spec, target)
        hold = {}
        for label, feats in (("base", spec["base"][target]), ("chosen", chosen)):
            pr = preds(df, feats, target, spec["val"] + spec["hold"])
            v = pr[pr.season.isin(spec["val"])]
            sd = float(np.std(v.pred - v.actual))
            hp = pr[pr.season.isin(spec["hold"])]
            hold[label] = {"mae": {int(k): round(x, 3) for k, x in mae(hp).items()}, "sd": round(sd, 3),
                           **market_scores(df, hp, target, sd, sport)}
        report[target] = {"chosen": chosen, "steps": log, "held_out": hold}
        print(target, json.dumps(report[target], indent=1), flush=True)
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "reports", f"{sport}_selection.json")
    json.dump(report, open(out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
