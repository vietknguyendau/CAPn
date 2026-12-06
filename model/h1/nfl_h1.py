"""
NFL first-half analysis, chronological (same design as nba_h1.py).
Usage: python nfl_h1.py <nfl_halves.parquet> <out.json>
"""
import json
import sys

import nflreadpy as nfl
import numpy as np
import pandas as pd

halves, OUT = sys.argv[1:3]
s = nfl.load_schedules().to_pandas()
s = s[(s.game_type == "REG") & s.home_score.notna() & s.spread_line.notna() & s.total_line.notna()]
h = pd.read_parquet(halves)
g = s.merge(h, on="game_id").sort_values(["gameday", "gametime"]).set_index("game_id")
g["H1_TOT"] = g.h1_home + g.h1_away
g["H1_MAR"] = g.h1_home - g.h1_away
g["TOT"] = g.home_score + g.away_score
g["MAR"] = g.home_score - g.away_score
g["CL_MAR"] = g.spread_line          # nflverse: positive = home favored
g["CL_TOT"] = g.total_line


def tendencies(g, share, slope, K):
    t = []
    for side, opp, sign in (("home", "away", 1), ("away", "home", -1)):
        t.append(pd.DataFrame({
            "game_id": g.index, "season": g.season, "week": g.week, "team": g[f"{side}_team"], "side": side,
            "XS": g[f"h1_{side}"] - share * g[f"{side}_score"],
            "XA": g[f"h1_{opp}"] - share * g[f"{opp}_score"],
            "XM": sign * (g.H1_MAR - slope * g.MAR)}))
    t = pd.concat(t).sort_values(["season", "week"])
    grp = t.groupby(["team", "season"])
    for c in ["XS", "XA", "XM"]:
        t[f"{c}_T"] = grp[c].transform(lambda x: x.shift(1).expanding().sum()).fillna(0) / (grp.cumcount() + K)
    H = t[t.side == "home"].set_index("game_id")
    A = t[t.side == "away"].set_index("game_id")
    return (H.XS_T + H.XA_T + A.XS_T + A.XA_T).reindex(g.index), (H.XM_T - A.XM_T).reindex(g.index)


def mae(p, a):
    return round(float((p - a).abs().mean()), 3)


report = {"by_season": {}, "tests": {}}
for S, x in g.groupby("season"):
    report["by_season"][int(S)] = {"games": len(x), "h1_share": round(float(x.H1_TOT.sum() / x.TOT.sum()), 4),
                                   "h1_margin_slope": round(float(np.polyfit(x.MAR, x.H1_MAR, 1)[0]), 3),
                                   "h1_tie_rate": round(float((x.H1_MAR == 0).mean()), 3)}
for S in (2023, 2024, 2025, 2026):
    tr = g[g.season < S]
    te = g[g.season == S].copy()
    b_t, a_t = np.polyfit(tr.CL_TOT, tr.H1_TOT, 1)
    b_m, a_m = np.polyfit(tr.CL_MAR, tr.H1_MAR, 1)
    share = tr.H1_TOT.sum() / tr.TOT.sum()
    slope = np.polyfit(tr.MAR, tr.H1_MAR, 1)[0]
    te["MKT_T"] = a_t + b_t * te.CL_TOT
    te["MKT_M"] = a_m + b_m * te.CL_MAR
    best = None
    trw = tr[tr.season >= S - 4]
    for K in (4, 8, 16, 32):
        tt, tm = tendencies(g, share, slope, K)
        for w in (0.0, 0.25, 0.5, 0.75, 1.0):
            e = (trw.H1_TOT - (a_t + b_t * trw.CL_TOT) - w * tt.loc[trw.index]).abs().mean() + \
                (trw.H1_MAR - (a_m + b_m * trw.CL_MAR) - w * tm.loc[trw.index]).abs().mean()
            if best is None or e < best[0]:
                best = (e, K, w)
    _, K, w = best
    tt, tm = tendencies(g, share, slope, K)
    te["TEN_T"] = te.MKT_T + w * tt.loc[te.index]
    te["TEN_M"] = te.MKT_M + w * tm.loc[te.index]
    tt8, tm8 = tendencies(g, share, slope, 8)
    r = {"games": len(te), "split_total": [round(a_t, 2), round(b_t, 3)], "split_margin": [round(a_m, 2), round(b_m, 3)],
         "tendency_fit": {"K": K, "weight": w},
         "Closing line split": {"total": mae(te.MKT_T, te.H1_TOT), "margin": mae(te.MKT_M, te.H1_MAR)},
         "Closing line / 2": {"total": mae(te.CL_TOT / 2, te.H1_TOT), "margin": mae(te.CL_MAR / 2, te.H1_MAR)},
         "Split + fitted tendencies": {"total": mae(te.TEN_T, te.H1_TOT), "margin": mae(te.TEN_M, te.H1_MAR)},
         "Split + raw tendencies": {"total": mae(te.MKT_T + tt8.loc[te.index], te.H1_TOT),
                                    "margin": mae(te.MKT_M + tm8.loc[te.index], te.H1_MAR)},
         "resid_sd": {"total": round(float((te.H1_TOT - te.MKT_T).std()), 2),
                      "margin": round(float((te.H1_MAR - te.MKT_M).std()), 2)}}
    for nm, adj, act, base in (("total", tt8, "H1_TOT", "MKT_T"), ("margin", tm8, "H1_MAR", "MKT_M")):
        a = adj.loc[te.index]
        pick = te[a.abs() >= 1.5]
        d = (pick[act] - pick[base]) * np.sign(a.loc[pick.index])
        r[f"raw_1.5pt_{nm}"] = {"games": len(pick), "followed": round(float((d > 0).mean()), 3)}
    report["tests"][int(S)] = r
    print(S, json.dumps(r))
# 1H margin key numbers (most recent 4 seasons)
rec = g[g.season >= 2022]
vc = rec.H1_MAR.abs().value_counts(normalize=True).sort_index()
report["h1_margin_key_numbers"] = {int(k): round(float(v), 3) for k, v in vc.items() if k <= 14}
print(report["by_season"])
print(report["h1_margin_key_numbers"])
json.dump(report, open(OUT, "w"), indent=1)
