"""
Freezes the production settings for live NBA props into model/config/props_nba.json:
blend shift and model weight per stat (fitted on every usable market season), simulation noise
(minutes errors by forecast size, stat dispersion) from all walk-forward test seasons, and each
stat's Phase 4 held-out record (shown on the page). No stat is marked validated: Phase 4 found none
that beats the closing line by more than chance.

Usage: NBA_DATA_DIR=<cache> python model/props/fit_live.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import market_test as mt  # noqa: E402
import projections as pj  # noqa: E402

DATA_DIR = os.environ["NBA_DATA_DIR"]
OUT = os.path.join(os.path.dirname(HERE), "config", "props_nba.json")


def main():
    t = pd.read_parquet(os.path.join(DATA_DIR, "projection_preds.parquet"))
    L = pd.concat([mt.lines(s) for s in mt.MARKET_SEASONS], ignore_index=True)
    df = mt.model_odds(t, L)
    rep = json.load(open(os.path.join(os.path.dirname(HERE), "backtest", "reports", "nba_props_market.json")))
    disp, resid = mt.noise(t)
    qs = np.linspace(0, 1, 201)
    cfg = {
        "version": "props-nba-0.1",
        "locked_at": dt.date.today().isoformat(),
        "ev_min": mt.EV_MIN,
        "sims": pj.N_SIM,
        "minutes_error_quantiles": {str(b): [round(float(x), 2) for x in np.quantile(resid[b], qs)] for b in resid},
        "minutes_bins": [20, 28, 34],
        "dispersion": {k: [round(v[0], 3), round(v[1], 2)] for k, v in disp.items()},
        "stats": {},
        "note": "No stat is validated: none beat the closing line by more than chance in Phase 4 (Dec 17, 2026). "
                "Leans are paper-tracked and labeled 'not validated'; Green requires validated=true.",
    }
    for k, name in mt.STAT_NAMES.items():
        a, w = mt.fit_blend(df[df.stat == k])
        held = rep["pooled_held_out"].get(name, {}).get("paper_bets_at_close", {})
        cfg["stats"][k] = {"name": name, "shift_a": a, "model_weight": w, "validated": False,
                           "candidate": k == "FG3",
                           "held_out": {"bets": held.get("bets", 0), "roi": held.get("roi"), "roi_90pct": held.get("roi_90pct")}}
    with open(OUT, "w") as f:
        json.dump(cfg, f, indent=2)
    print(json.dumps({k: v for k, v in cfg["stats"].items()}, indent=1), cfg["dispersion"])


if __name__ == "__main__":
    main()
