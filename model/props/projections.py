"""
Phase 3: NBA player projections (points, rebounds, assists, threes, PRA) and a player Monte Carlo.

projection = Phase 2 minutes forecast x per-minute rate forecast. The rate model reads, from earlier
games only: the player's recency-weighted and season per-minute production (shots, threes, free
throws, rebounds, assists, turnovers); shots, assists and rebounds left behind by teammates listed out
on the pre-game injury report; the opponent's defense against his position; both teams' pace; rest.

The simulation (seeded) draws minutes from the minutes model's past errors, then each stat from a
negative binomial around rate x minutes, with dispersion fitted on earlier seasons. Points,
rebounds and assists share the minutes draw, so PRA keeps their correlation.

Test: walk-forward by season against season average, last-10 and last-5; feature-group ablation;
80% ranges should hold about 80% of results. The book's line is shown as a reference only:
judging against the market is Phase 4.

Usage: NBA_DATA_DIR=<cache> python model/props/projections.py
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import minutes as mm  # noqa: E402

DATA_DIR = os.environ.get("NBA_DATA_DIR")
TEST = mm.TEST
STATS = {"PTS": "points", "REB": "rebounds", "AST": "assists", "FG3": "three_point_field_goals_made"}
RAW = {"FGA": "field_goals_attempted", "FG3A": "three_point_field_goals_attempted", "FTA": "free_throws_attempted",
       "OREB": "offensive_rebounds", "DREB": "defensive_rebounds", "TOV": "turnovers"}
PROP_TYPES = {"Total Points": "PTS", "Total Rebounds": "REB", "Total Assists": "AST",
              "Total 3-Point Field Goals": "FG3", "Total Points, Rebounds, and Assists": "PRA"}
K_PRIOR = 300.0      # last season's per-minute rate counts like this many minutes of this season
N_SIM = 1000
SEED = 20261217


def rates(p):
    """Per-minute production from earlier games: recency-weighted (half-lives 4 and 12 games) and season."""
    for k, c in {**STATS, **RAW}.items():
        p[k] = pd.to_numeric(p[c], errors="coerce").fillna(0.0)
    p = p.sort_values(["athlete_id", "date"])
    g = p.groupby("athlete_id")
    feats = []
    for k in list(STATS) + list(RAW):
        for h in (4, 12):
            num = g[k].transform(lambda s, h=h: s.ewm(halflife=h).mean().shift(1))
            den = g.MIN.transform(lambda s, h=h: s.ewm(halflife=h).mean().shift(1))
            p[f"R_{k}_{h}"] = num / den
            feats.append(f"R_{k}_{h}")
        gs = p.groupby(["athlete_id", "season"])
        szn_k, szn_m = gs[k].cumsum() - p[k], gs.MIN.cumsum() - p.MIN
        last = p.groupby(["athlete_id", "season"]).apply(lambda x: x[k].sum() / max(x.MIN.sum(), 1), include_groups=False)
        last = last.rename("prev").reset_index()
        last["season"] += 1
        prev = p[["athlete_id", "season"]].merge(last, on=["athlete_id", "season"], how="left").prev.to_numpy()
        prior = np.where(np.isnan(prev), (szn_k / szn_m.replace(0, np.nan)).fillna(0).to_numpy(), prev)
        p[f"R_{k}_SZN"] = (szn_k + K_PRIOR * prior) / (szn_m + K_PRIOR)
        feats.append(f"R_{k}_SZN")
        # per-game averages for the simple baselines
        p[f"{k}_AVG_SZN"] = (szn_k / gs.cumcount().replace(0, np.nan))
        p[f"{k}_L5"] = g[k].transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
        p[f"{k}_L10"] = g[k].transform(lambda s: s.shift(1).rolling(10, min_periods=1).mean())
    return p, feats


def context(p):
    """Pace for both teams and the opponent's defense against the player's position, from earlier games."""
    tg = p.groupby(["team_id", "game_id"], as_index=False).agg(
        date=("date", "first"), season=("season", "first"), opp_id=("opponent_team_id", "first"),
        FGA=("FGA", "sum"), FTA=("FTA", "sum"), OREB=("OREB", "sum"), TOV=("TOV", "sum"), MINS=("MIN", "sum"))
    tg["PACE"] = (tg.FGA + 0.44 * tg.FTA - tg.OREB + tg.TOV) / (tg.MINS / 5).clip(lower=40) * 48
    tg = tg.sort_values(["team_id", "date"])
    tg["PACE_EW"] = tg.groupby("team_id").PACE.transform(lambda s: s.ewm(halflife=10).mean().shift(1))
    pace = tg[["team_id", "game_id", "PACE_EW"]]
    p = p.merge(pace.rename(columns={"PACE_EW": "PACE_TEAM"}), on=["team_id", "game_id"], how="left")
    p = p.merge(pace.rename(columns={"team_id": "opponent_team_id", "PACE_EW": "PACE_OPP"}),
                on=["opponent_team_id", "game_id"], how="left")
    # what each defense allows per 36 minutes to each position, recency-weighted, relative to the league that season
    allow = p.groupby(["opponent_team_id", "game_id", "pos"], as_index=False).agg(
        date=("date", "first"), season=("season", "first"), MINS=("MIN", "sum"), **{k: (k, "sum") for k in STATS})
    allow = allow.sort_values(["opponent_team_id", "pos", "date"])
    feats = ["PACE_TEAM", "PACE_OPP"]
    for k in STATS:
        allow[f"A_{k}"] = allow[k] / allow.MINS.clip(lower=1) * 36
        ga = allow.groupby(["opponent_team_id", "pos"])
        num = ga[k].transform(lambda s: s.ewm(halflife=15).mean().shift(1))
        den = ga.MINS.transform(lambda s: s.ewm(halflife=15).mean().shift(1))
        lg = allow.groupby(["season", "pos"])[k].transform("sum") / allow.groupby(["season", "pos"]).MINS.transform("sum")
        allow[f"OPP_{k}"] = (num / den) / lg
        feats.append(f"OPP_{k}")
    p = p.merge(allow[["opponent_team_id", "game_id", "pos"] + [f"OPP_{k}" for k in STATS]],
                on=["opponent_team_id", "game_id", "pos"], how="left")
    return p, feats


GROUP_EXTRA = {
    "vacated": ["VAC_USG", "VAC_AST", "VAC_REB", "VAC_PRE", "VAC_PRE_POS"],
}
# Dropped after the Dec 17 ablation (no consistent gain in the rate model; rest already shapes the
# minutes forecast): rest (B2B, DAYS_OFF, OWN_STATUS, MISSED_STREAK) and home court (HOME_G).
ABLATE = os.environ.get("ABLATE", "0") == "1"


def fit_rate(train, feats, k):
    tr = train[train.MIN >= 6]
    m = HistGradientBoostingRegressor(loss="poisson", max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                      min_samples_leaf=100, l2_regularization=1.0, random_state=11)
    m.fit(tr[feats], tr[k] / tr.MIN, sample_weight=tr.MIN)
    return m


def main_lines():
    """The book's main line per player, game and stat (closest to even money), from the free archive."""
    def am(x):
        x = pd.to_numeric(pd.Series(x).astype(str).str.upper().replace({"EVEN": "+100"}).str.replace("+", "", regex=False), errors="coerce")
        return np.where(x > 0, 100 / (x + 100), np.where(x < 0, -x / (-x + 100), np.nan))
    out = []
    for s in TEST:
        f = os.path.join(DATA_DIR or "", f"nba_props_{s}.parquet")
        if not (DATA_DIR and os.path.exists(f)):
            continue
        d = pd.read_parquet(f, columns=["event_id", "athlete_id", "type", "seq", "price", "target"])
        d = d[d.type.isin(PROP_TYPES) & d.price.notna() & d.athlete_id.notna()].sort_values(["event_id", "athlete_id", "type", "seq"])
        d["k"] = d.groupby(["event_id", "athlete_id", "type"]).cumcount()
        o, u = d[d.k % 2 == 0].copy(), d[d.k % 2 == 1].copy()
        o["pair"], u["pair"] = o.k // 2, u.k // 2
        m = o.merge(u[["event_id", "athlete_id", "type", "pair", "price", "target"]], on=["event_id", "athlete_id", "type", "pair"], suffixes=("", "_u"))
        m = m[m.target == m.target_u]
        po, pu = am(m.price), am(m.price_u)
        m["p_over"] = po / (po + pu)
        m = m.assign(dist=(m.p_over - 0.5).abs()).sort_values("dist").drop_duplicates(["event_id", "athlete_id", "type"])
        m["stat"] = m.type.map(PROP_TYPES)
        m["season"] = s
        out.append(m[["event_id", "athlete_id", "stat", "target", "p_over", "season"]])
    if not out:
        return pd.DataFrame(columns=["game_id", "athlete_id", "stat", "line", "p_over_book", "season"])
    x = pd.concat(out).rename(columns={"event_id": "game_id", "target": "line", "p_over": "p_over_book"})
    x["game_id"], x["athlete_id"] = x.game_id.astype(int), x.athlete_id.astype(int)
    return x


def simulate(df, disp, resid, n=N_SIM, seed=SEED):
    """Seeded draws: minutes from past minutes errors (by forecast size), then each stat (negative binomial)."""
    rng = np.random.default_rng(seed)
    bins = np.digitize(df.pred_min.to_numpy(), [20, 28, 34])
    m = np.empty((len(df), n), dtype=np.float32)
    for b in range(4):
        idx = np.where(bins == b)[0]
        if len(idx):
            r = resid[b]
            m[idx] = np.clip(df.pred_min.to_numpy()[idx, None] + rng.choice(r, size=(len(idx), n)), 0, 53)
    draws = {}
    for k in STATS:
        # Var(y) = c*mu + mu^2/r: y = c * NegBin(mean mu/c, r). c > 1 when a stat comes in chunks (points: 2s and 3s)
        c, r = disp[k]
        mu = np.maximum(df[f"rate_{k}"].to_numpy()[:, None] * m, 1e-6) / c
        x = rng.negative_binomial(r, r / (r + mu))
        draws[k] = (np.round(c * x) if c != 1.0 else x).astype(np.float32)
    draws["PRA"] = draws["PTS"] + draws["REB"] + draws["AST"]
    return draws


def main():
    p = mm.build()
    p["game_id"], p["athlete_id"] = p.game_id.astype(int), p.athlete_id.astype(int)
    p, rate_feats = rates(p)
    p, ctx_feats = context(p)
    p["HOME_G"] = (p.home_away == "home").astype(int)
    mins = pd.read_parquet(os.path.join(DATA_DIR, "minutes_preds.parquet"), columns=["game_id", "athlete_id", "pred"])
    mins = mins.rename(columns={"pred": "pred_min"})
    p = p.merge(mins, on=["game_id", "athlete_id"], how="left")
    groups = {"recent_rates": rate_feats, "opponent_pace": ctx_feats, **GROUP_EXTRA}
    all_feats = [f for g in groups.values() for f in g]

    test = []
    for s in TEST:
        tr, te = p[p.season < s], p[(p.season == s) & p.pred_min.notna() & p.R_PTS_SZN.notna()].copy()
        for k in STATS:
            te[f"rate_{k}"] = fit_rate(tr, all_feats, k).predict(te[all_feats])
            te[f"proj_{k}"] = te[f"rate_{k}"] * te.pred_min
            te[f"naive_{k}"] = te[f"R_{k}_SZN"] * te.pred_min
        test.append(te)
    t = pd.concat(test)
    t["proj_PRA"] = t.proj_PTS + t.proj_REB + t.proj_AST
    for b in ("AVG_SZN", "L5", "L10"):
        t[f"PRA_{b}"] = t[f"PTS_{b}"] + t[f"REB_{b}"] + t[f"AST_{b}"]
    t["PRA"] = t.PTS + t.REB + t.AST
    t["naive_PRA"] = t.naive_PTS + t.naive_REB + t.naive_AST

    lines = main_lines()
    report = {"mae": {}, "ablation": {}, "simulation": {}, "notes": []}
    for k in list(STATS) + ["PRA"]:
        L = lines[lines.stat == k][["game_id", "athlete_id", "line"]]
        x = t.merge(L, on=["game_id", "athlete_id"], how="inner")
        x = x[x[f"{k}_AVG_SZN"].notna()]
        rows = {}
        for s, y in list(x.groupby("season")) + [("all", x)]:
            lab = s if s == "all" else f"{s - 1}-{str(s)[2:]}"
            e = lambda c: round(float((y[c] - y[k]).abs().mean()), 3)  # noqa: E731
            rows[lab] = {"n": int(len(y)), "model": e(f"proj_{k}"), "season_rate_x_minutes": e(f"naive_{k}"),
                         "season_avg": e(f"{k}_AVG_SZN"), "last_10": e(f"{k}_L10"), "last_5": e(f"{k}_L5"),
                         "book_line_reference": e("line")}
        report["mae"][k] = rows

    # ablation: drop one group of rate inputs at a time (players with a prop line for that stat)
    for gname, gf in (groups.items() if ABLATE else []):
        if gname == "recent_rates":
            continue
        feats = [f for f in all_feats if f not in gf]
        res = {}
        for k in STATS:
            L = lines[lines.stat == k][["game_id", "athlete_id"]]
            per = {}
            for s in TEST:
                tr = p[p.season < s]
                te = t[t.season == s].merge(L, on=["game_id", "athlete_id"])
                if not len(te):
                    continue
                alt = fit_rate(tr, feats, k).predict(te[feats]) * te.pred_min
                per[f"{s - 1}-{str(s)[2:]}"] = round(float((alt - te[k]).abs().mean() - (te[f"proj_{k}"] - te[k]).abs().mean()), 3)
            res[k] = per
        report["ablation"][f"without {gname}"] = res

    # simulation: dispersion and minutes errors from earlier test seasons only; judged on 2025-26 onward
    for s in TEST[1:]:
        past, cur = t[t.season < s], t[t.season == s].copy()
        resid = {}
        bins = np.digitize(past.pred_min.to_numpy(), [20, 28, 34])
        for b in range(4):
            resid[b] = (past.MIN - past.pred_min).to_numpy()[bins == b].astype(np.float32)
        disp = {}
        for k in STATS:
            # fit E[(y - mu)^2] = c*mu + mu^2/r on earlier seasons (mu from the rate model and actual minutes)
            mu = (past[f"rate_{k}"] * past.MIN).to_numpy()
            y = past[k].to_numpy()
            A = np.column_stack([mu, mu ** 2])
            (c, b), *_ = np.linalg.lstsq(A, (y - mu) ** 2, rcond=None)
            if k == "PTS":   # points come in 2s and 3s: chunked negative binomial
                disp[k] = (float(np.clip(c, 1.0, 4.0)), float(np.clip(1 / max(b, 1e-4), 0.5, 500)))
            else:            # one-at-a-time counts: plain negative binomial, method of moments
                excess = np.mean((y - mu) ** 2) - np.mean(mu)
                disp[k] = (1.0, float(np.clip(np.mean(mu ** 2) / max(excess, 1e-6), 0.5, 500)))
        out = {}
        for k in list(STATS) + ["PRA"]:
            L = lines[(lines.stat == k) & (lines.season == s)][["game_id", "athlete_id", "line", "p_over_book"]]
            x = cur.merge(L, on=["game_id", "athlete_id"])
            if not len(x):
                continue
            pit, p_over, sim_mean = [], [], []
            rng = np.random.default_rng(SEED + s)
            for i in range(0, len(x), 4000):
                ch = x.iloc[i:i + 4000]
                d = simulate(ch, disp, resid, seed=SEED + s * 1000 + i)[k]
                y = ch[k].to_numpy()[:, None]
                # randomized PIT for whole-number outcomes: uniform on [P(D<y), P(D<=y)]
                lo, hi = (d < y).mean(axis=1), (d <= y).mean(axis=1)
                pit.append(lo + rng.random(len(lo)) * (hi - lo))
                ln = ch.line.to_numpy()[:, None]
                p_over.append((d > ln).mean(axis=1) / np.maximum((d != ln).mean(axis=1), 1e-9))
                sim_mean.append(d.mean(axis=1))
            pit, p_over, sim_mean = map(np.concatenate, (pit, p_over, sim_mean))
            y, line = x[k].to_numpy(), x.line.to_numpy()
            keep = y != line
            over = (y > line)[keep].astype(float)
            out[k] = {"n": int(len(x)), "inside_80pct_range": round(float(((pit > 0.1) & (pit < 0.9)).mean()), 3),
                      "below_10th": round(float((pit <= 0.1).mean()), 3), "above_90th": round(float((pit >= 0.9).mean()), 3),
                      "below_median": round(float((pit < 0.5).mean()), 3),
                      "mean_bias": round(float((sim_mean - y).mean()), 3),
                      "preview_brier_model": round(float(np.mean((p_over[keep] - over) ** 2)), 4),
                      "preview_brier_book": round(float(np.mean((x.p_over_book.to_numpy()[keep] - over) ** 2)), 4)}
        report["simulation"][f"{s - 1}-{str(s)[2:]}"] = {"variance_fit_c_r": {k: [round(v[0], 2), round(v[1], 1)] for k, v in disp.items()}, "by_stat": out}
    if not ABLATE:
        prev = os.path.join(os.path.dirname(HERE), "backtest", "reports", "nba_projections_ablation.json")
        if os.path.exists(prev):
            report["ablation"] = json.load(open(prev))
    report["notes"].append("MAE on player-games with a book line for that stat. book_line_reference = the line itself used as a "
                           "forecast (reference only; market tests are Phase 4). preview_brier_* compare over/under odds at the "
                           "book's line: model simulation vs the book's no-vig price; also Phase 4 territory.")
    if not mm.QUICK:
        path = os.path.join(os.path.dirname(HERE), "backtest", "reports", "nba_projections.json")
        with open(path, "w") as f:
            json.dump(report, f, indent=2)
    print(json.dumps(report, indent=1))
    if DATA_DIR:
        keep = ["game_id", "athlete_id", "season", "date", "MIN", "pred_min"] + [c for c in t.columns if c.startswith(("proj_", "rate_"))] + list(STATS) + ["PRA"]
        t[keep].to_parquet(os.path.join(DATA_DIR, "projection_preds.parquet"), index=False)


if __name__ == "__main__":
    main()
