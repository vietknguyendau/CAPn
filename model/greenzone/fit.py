"""
Learn Green Zone 2.0 settings on validation seasons, lock them, then score them on later (held-out) seasons.

  python model/greenzone/fit.py            # both sports; writes model/config/greenzone.json and reports

Validation (learn):  NBA 2022-23            NFL 2017-2022
Held out (score):    NBA 2025-26, 2026-27   NFL 2023-2026
(NBA 2023-24 and 2024-25 have no free closing lines.)
Model predictions are the deployed ridge, walk-forward (retrained weekly), with leak-free NBA injuries.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.dirname(HERE)
ROOT = os.path.dirname(MODEL)
sys.path[:0] = [HERE, MODEL, os.path.join(MODEL, "backtest")]

import gz  # noqa: E402

SPLITS = {"nba": {"val": [2023], "test": [2026, 2027]},
          "nfl": {"val": [2017, 2018, 2019, 2020, 2021, 2022], "test": [2023, 2024, 2025, 2026]}}
W_GRID = [round(x, 2) for x in np.arange(0, 1.01, 0.05)]
EV_GRID = [0.01, 0.02, 0.03, 0.04, 0.05]
KEY_MAX = 30
RULES = {   # operational rules (not learnable from closing lines); documented in the results doc
    "ev_min_default": 0.02, "ev_low_min": 0.0, "low_sd_factor": 1.2, "min_books": 3,
    "max_odds_age_min": {"nba": 90, "nfl": 180}, "max_injury_age_min": 120,
}


def predictions(sport):
    import data as D
    import models as Mod
    import run as R
    if sport == "nba":
        df, meta = D.nba_data(list(range(2021, 2028)), injury_source="official_report")
        import nba_model as M
        alpha = M.CFG["ridge_alpha"]
    else:
        df, meta = D.nfl_data(list(range(2015, 2027)))
        import nfl_model as N
        alpha = N.CFG["ridge_alpha"]
    df = df.reset_index(drop=True)
    seasons = SPLITS[sport]["val"] + SPLITS[sport]["test"]
    pr = R.walk_forward(df, meta, lambda: [Mod.RidgeFixed(meta, alpha)], seasons)["ridge (as deployed)"]
    pr = pr.dropna(subset=["home_spread", "total_line", "price_home", "price_away", "price_over", "price_under"])
    return pr


def key_weights(v, sd):
    """How often each final |margin| happens vs. what a smooth curve around the closing line predicts."""
    obs = np.zeros(KEY_MAX + 1)
    exp = np.zeros(KEY_MAX + 1)
    for m, spread in zip(v.MARGIN, v.home_spread):
        if abs(m) <= KEY_MAX:
            obs[int(abs(m))] += 1
        ks, p = gz.dist(-spread, sd)
        for k, pk in zip(ks, p):
            if abs(k) <= KEY_MAX:
                exp[abs(k)] += pk
    return [round(float((o + 2) / (e + 2)), 4) for o, e in zip(obs, exp)]   # light smoothing


def probs(r, P, side_kind):
    """Market, model and blended decided-probability for home (spread) or over (total) at the closing line."""
    if side_kind == "spread":
        sd_m, sd_f, w8, side, line = P["sd_market_margin"], P["sd_model_margin"], P["margin_weights"], "home", r.home_spread
        q = gz.no_vig(r.price_home, r.price_away)
        mu_f = r.pred_margin
    else:
        sd_m, sd_f, w8, side, line = P["sd_market_total"], P["sd_model_total"], P.get("total_weights"), "over", r.total_line
        q = gz.no_vig(r.price_over, r.price_under)
        mu_f = r.pred_total
    mu_m = gz.center_from_price(q, side, line, sd_m, w8)
    ks, p = gz.dist(mu_m, sd_m, w8)
    win, push = gz.outcome(ks, p, side, line)
    kf, pf = gz.dist(mu_f, sd_f, w8)
    p_f = gz.decided(*gz.outcome(kf, pf, side, line))
    return gz.decided(win, push), p_f, push, mu_m, mu_f


def actual(r, kind):
    if kind == "spread":
        c = r.MARGIN + r.home_spread
    else:
        c = r.TOTAL - r.total_line
    return 1.0 if c > 0 else 0.0 if c < 0 else 0.5


def classify_rows(rows, P, ev_min):
    """Single book (closing DraftKings): best side by EV, its class, and the bet result."""
    out = []
    for kind in ("spread", "total"):
        w = P["trust"][kind]
        for r in rows.itertuples():
            p_m, p_f, push, mu_m, mu_f = probs(r, P, kind)
            y = actual(r, kind)
            best = None
            for side_a, pa, pb in ((True, r.price_home, r.price_away), (False, r.price_away, r.price_home)) if kind == "spread" \
                    else ((True, r.price_over, r.price_under), (False, r.price_under, r.price_over)):
                pm, pf = (p_m, p_f) if side_a else (1 - p_m, 1 - p_f)
                pbl = gz.blend(pm, pf, w)
                e = gz.ev(pbl, push, pa)
                # cautious version: market only, outcome spread widened (any line-shopping gain shrinks)
                e_low = gz.ev(pm, push, pa)
                if best is None or e > best["ev"]:
                    best = {"side_a": side_a, "ev": e, "ev_low": e_low, "p_fund": pf, "price": pa}
            if best["ev"] <= 0:
                cls = "red"
            elif best["ev"] >= ev_min and best["ev_low"] > RULES["ev_low_min"] and best["p_fund"] > 0.5:
                cls = "green"
            else:
                cls = "yellow"
            o = y if best["side_a"] else (1 - y if y != 0.5 else 0.5)
            profit = 0.0 if o == 0.5 else (gz.to_decimal(best["price"]) - 1 if o == 1 else -1.0)
            out.append({"season": r.season, "kind": kind, "cls": cls, "ev": best["ev"], "profit": profit})
    return pd.DataFrame(out)


def fit(sport):
    pr = predictions(sport)
    val = pr[pr.season.isin(SPLITS[sport]["val"])]
    P = {
        "sd_market_margin": round(float((val.MARGIN + val.home_spread).std()), 3),
        "sd_market_total": round(float((val.TOTAL - val.total_line).std()), 3),
        "sd_model_margin": round(float((val.MARGIN - val.pred_margin).std()), 3),
        "sd_model_total": round(float((val.TOTAL - val.pred_total).std()), 3),
    }
    P["margin_weights"] = key_weights(val, P["sd_market_margin"])
    # Trust weight: how far to move from the market toward the model, chosen by validation log loss.
    trust = {}
    for kind in ("spread", "total"):
        pm, pf, y = [], [], []
        for r in val.itertuples():
            a, b, _, _, _ = probs(r, P, kind)
            t = actual(r, kind)
            if t != 0.5:
                pm.append(a), pf.append(b), y.append(t)
        y = np.array(y)

        def ll(w):
            p = np.array([gz.blend(a, b, w) for a, b in zip(pm, pf)])
            p = np.clip(p, 1e-6, 1 - 1e-6)
            return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
        scores = {w: ll(w) for w in W_GRID}
        trust[kind] = {"weight": min(scores, key=scores.get), "val_log_loss": round(min(scores.values()), 5),
                       "val_log_loss_market": round(scores[0.0], 5), "games": len(y)}
    P["trust"] = {k: v["weight"] for k, v in trust.items()}
    # EV threshold: the smallest one whose validation Green bets did not lose, with at least 50 bets.
    ev_min, ev_scan = None, {}
    for thr in EV_GRID:
        c = classify_rows(val, P, thr)
        g = c[c.cls == "green"]
        ev_scan[thr] = {"bets": int(len(g)), "roi": round(float(g.profit.mean()), 4) if len(g) else None}
        if ev_min is None and len(g) >= 50 and g.profit.mean() >= 0:
            ev_min = thr
    P["ev_min"] = ev_min if ev_min is not None else RULES["ev_min_default"]
    P["ev_min_learned"] = ev_min is not None
    return pr, P, trust, ev_scan


def score(pr, P, sport):
    """Locked settings on held-out seasons."""
    test = pr[pr.season.isin(SPLITS[sport]["test"])]
    out = {}
    for kind in ("spread", "total"):
        w = P["trust"][kind]
        pm, pb, y = [], [], []
        for r in test.itertuples():
            a, b, _, _, _ = probs(r, P, kind)
            t = actual(r, kind)
            if t != 0.5:
                pm.append(a), pb.append(gz.blend(a, b, w)), y.append(t)
        pm, pb, y = map(np.array, (pm, pb, y))
        bri = lambda p: float(np.mean((p - y) ** 2))  # noqa: E731
        out[kind] = {"games": int(len(y)), "brier_market": round(bri(pm), 5), "brier_blend": round(bri(pb), 5)}
    c = classify_rows(test, P, P["ev_min"])
    cls = {}
    for (kind, k), g in c.groupby(["kind", "cls"]):
        cls.setdefault(kind, {})[k] = {"games": int(len(g)), "roi_if_bet": round(float(g.profit.mean()), 4)}
    out["classes_single_book"] = cls
    return out


def vectors(P_all):
    """Worked cases the website's JavaScript must reproduce exactly (test/gz_vectors.json)."""
    cases = []
    for sport, P in P_all.items():
        for side, line, pa, pb, mu_f in (("home", -6.5, -110, -110, 9.0), ("away", 3.0, -105, -115, -1.0),
                                        ("home", -3.0, -120, 100, 2.5)):
            q = gz.no_vig(pa, pb)
            qq = q if side == "home" else q
            mu = gz.center_from_price(qq, side, line, P["sd_market_margin"], P["margin_weights"])
            ks, p = gz.dist(mu, P["sd_market_margin"], P["margin_weights"])
            w, push = gz.outcome(ks, p, side, line)
            for alt in (line, line + 0.5, line + 1.0):
                aw, ap = gz.outcome(ks, p, side, alt)
                cases.append({"sport": sport, "kind": "spread", "side": side, "line": line, "pa": pa, "pb": pb,
                              "center": round(mu, 4), "alt": alt, "win": round(aw, 6), "push": round(ap, 6)})
        for side, line, pa, pb in (("over", 228.5, -110, -110), ("under", 44.0, -105, -115)):
            q = gz.no_vig(pa, pb)
            mu = gz.center_from_price(q, side, line, P["sd_market_total"])
            ks, p = gz.dist(mu, P["sd_market_total"])
            for alt in (line, line - 1.0):
                aw, ap = gz.outcome(ks, p, side, alt)
                cases.append({"sport": sport, "kind": "total", "side": side, "line": line, "pa": pa, "pb": pb,
                              "center": round(mu, 4), "alt": alt, "win": round(aw, 6), "push": round(ap, 6)})
    return cases


def main():
    P_all, report = {}, {}
    for sport in ("nba", "nfl"):
        print(f"{sport}: fitting", flush=True)
        pr, P, trust, ev_scan = fit(sport)
        P_all[sport] = P
        report[sport] = {"splits": SPLITS[sport], "validation": {"trust": trust, "ev_threshold_scan": ev_scan},
                         "held_out": score(pr, P, sport)}
        print(json.dumps(report[sport], indent=1, default=str), flush=True)
    cfg = {"version": "gz-1.0", "locked_at": dt.date.today().isoformat(),
           "_note": "Learned on validation seasons only, then locked; scored on held-out seasons (model/greenzone/report.json). "
                    "api/_config.js must carry the same numbers (checked by test/api.test.js).",
           "splits": SPLITS, "rules": RULES, **{s: P for s, P in P_all.items()}}
    json.dump(cfg, open(os.path.join(MODEL, "config", "greenzone.json"), "w"), indent=1)
    json.dump(report, open(os.path.join(HERE, "report.json"), "w"), indent=1, default=str)
    json.dump(vectors(P_all), open(os.path.join(ROOT, "test", "gz_vectors.json"), "w"), indent=1)
    print("locked model/config/greenzone.json")


if __name__ == "__main__":
    main()
