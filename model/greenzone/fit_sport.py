"""
Green Zone settings for NCAAF and NHL, learned on the same selection seasons used to pick model inputs
(model/backtest/select_sport.py), then locked into model/config/greenzone.json next to NBA and NFL.

  python model/greenzone/fit_sport.py ncaaf nhl
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.dirname(HERE)
sys.path[:0] = [HERE, MODEL, os.path.join(MODEL, "backtest")]

import fit as F  # noqa: E402
import gz  # noqa: E402
import select_sport as SS  # noqa: E402

AGE = {"ncaaf": 180, "nhl": 90, "ncaab": 120}
TOTAL_MAX = 20


def total_weights(v, sd):
    """How often each final total happens vs. a smooth curve around the closing total (hockey: few goals)."""
    obs, exp = np.zeros(TOTAL_MAX + 1), np.zeros(TOTAL_MAX + 1)
    for t, line in zip(v.TOTAL, v.total_line):
        if 0 <= t <= TOTAL_MAX:
            obs[int(t)] += 1
        ks, p = gz.dist(line, sd)
        for k, pk in zip(ks, p):
            if 0 <= k <= TOTAL_MAX:
                exp[k] += pk
    return [round(float((o + 2) / (e + 2)), 4) for o, e in zip(obs, exp)]


def rows(sport):
    spec = SS.SPEC[sport]
    import config
    cfg = config.load(sport)
    df = SS.data(sport)
    pm = SS.preds(df, cfg["margin_features"], "MARGIN", spec["val"] + spec["hold"])
    pt = SS.preds(df, cfg["total_features"], "TOTAL", spec["val"] + spec["hold"])
    r = df.loc[pm.index, ["season", "MARGIN", "TOTAL", "home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"]].copy()
    r["pred_margin"], r["pred_total"] = pm.pred, pt.pred
    for c in ["price_home", "price_away", "price_over", "price_under"]:
        r[c] = pd.to_numeric(r[c], errors="coerce").fillna(-110)      # NCAAF 2023-24 lines have no prices
    return r.dropna(subset=["home_spread", "total_line"]), spec


def fit_sport(sport):
    r, spec = rows(sport)
    val = r[r.season.isin(spec["val"])]
    P = {"sd_market_margin": round(float((val.MARGIN + val.home_spread).std()), 3),
         "sd_market_total": round(float((val.TOTAL - val.total_line).std()), 3),
         "sd_model_margin": round(float((val.MARGIN - val.pred_margin).std()), 3),
         "sd_model_total": round(float((val.TOTAL - val.pred_total).std()), 3)}
    P["margin_weights"] = F.key_weights(val, P["sd_market_margin"])
    if sport == "nhl":
        P["total_weights"] = total_weights(val, P["sd_market_total"])
    trust = {}
    for kind in ("spread", "total"):
        pm, pf, y = [], [], []
        for x in val.itertuples():
            a, b, _, _, _ = F.probs(x, P, kind)
            t = F.actual(x, kind)
            if t != 0.5:
                pm.append(a), pf.append(b), y.append(t)
        y = np.array(y)

        def ll(w):
            p = np.clip([gz.blend(a, b, w) for a, b in zip(pm, pf)], 1e-6, 1 - 1e-6)
            return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
        sc = {w: ll(w) for w in F.W_GRID}
        trust[kind] = {"weight": min(sc, key=sc.get), "val_log_loss": round(min(sc.values()), 5),
                       "val_log_loss_market": round(sc[0.0], 5), "games": len(y)}
    P["trust"] = {k: v["weight"] for k, v in trust.items()}
    P["ev_min"], P["ev_min_learned"] = F.RULES["ev_min_default"], False
    held = F.score(r.assign(price_home=r.price_home), P, sport) if False else None
    # Held-out: market vs blended probability with the locked settings.
    test = r[r.season.isin(spec["hold"])]
    out = {}
    for kind in ("spread", "total"):
        pmk, pbk, y = [], [], []
        for x in test.itertuples():
            a, b, _, _, _ = F.probs(x, P, kind)
            t = F.actual(x, kind)
            if t != 0.5:
                pmk.append(a), pbk.append(gz.blend(a, b, P["trust"][kind])), y.append(t)
        y = np.array(y)
        out[kind] = {"games": int(len(y)), "brier_market": round(float(np.mean((np.array(pmk) - y) ** 2)), 5),
                     "brier_blend": round(float(np.mean((np.array(pbk) - y) ** 2)), 5)}
    c = F.classify_rows(test, P, P["ev_min"])
    out["classes_single_book"] = {f"{k}:{cl}": {"games": int(len(g)), "roi_if_bet": round(float(g.profit.mean()), 4)}
                                  for (k, cl), g in c.groupby(["kind", "cls"])}
    return P, {"validation_trust": trust, "held_out": out}


def main():
    path = os.path.join(MODEL, "config", "greenzone.json")
    cfg = json.load(open(path))
    report_path = os.path.join(HERE, "report.json")
    report = json.load(open(report_path))
    for sport in sys.argv[1:]:
        P, rep = fit_sport(sport)
        cfg[sport] = P
        cfg["rules"]["max_odds_age_min"][sport] = AGE[sport]
        report[sport] = rep
        print(sport, json.dumps({k: v for k, v in P.items() if "weights" not in k}), json.dumps(rep), flush=True)
    cfg["version"] = "gz-1.2"
    cfg["_note"] = ("gz-1.2 (Dec 19, 2026): adds NCAAB. gz-1.1 (Dec 12, 2026) added NCAAF and NHL, learned on their selection "
                    "seasons and scored on held-out seasons (model/greenzone/fit_sport.py). NBA and NFL settings unchanged "
                    "from gz-1.0 (locked 2026-12-06).")
    json.dump(cfg, open(path, "w"), indent=1)
    json.dump(report, open(report_path, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
