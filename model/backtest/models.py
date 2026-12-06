"""Models compared by the backtest. Each fits on games before a date and predicts margin and total.

The spread of results around each prediction (used to turn points into probabilities) is measured on the
last 20% of the training games after fitting on the first 80%, so it is out of sample too.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

ALPHAS = [0.1, 1.0, 10.0, 100.0, 1000.0]


def _split(train, frac=0.8):
    cut = int(len(train) * frac)
    return train.iloc[:cut], train.iloc[cut:]


class Base:
    name = "base"
    recenter = False

    def __init__(self, meta):
        self.meta = meta

    def make(self, target):
        raise NotImplementedError

    def feats(self, target):
        return self.meta["margin_feats"] if target == "MARGIN" else self.meta["total_feats"]

    def fit(self, train):
        self.models, self.sd = {}, {}
        for target in ("MARGIN", "TOTAL"):
            f = self.feats(target)
            a, b = _split(train)
            m = self.make(target, a).fit(a[f], a[target])
            self.sd[target] = float(np.std(b[target] - m.predict(b[f]), ddof=1))
            self.models[target] = self.make(target, train).fit(train[f], train[target])
        return self

    def predict(self, df):
        return {t: self.models[t].predict(df[self.feats(t)]) for t in ("MARGIN", "TOTAL")}


class Linear(Base):
    """Plain regression on a few features (season averages, or basic efficiency)."""

    def __init__(self, meta, name, key):
        super().__init__(meta)
        self.name, self.key = name, key

    def feats(self, target):
        return self.meta[self.key]["margin" if target == "MARGIN" else "total"]

    def make(self, target, data):
        return Ridge(alpha=1e-6)


class RidgeFixed(Base):
    """The model as deployed: fixed penalty from config, totals recentered on recent misses (NBA)."""

    def __init__(self, meta, alpha, name="ridge (as deployed)"):
        super().__init__(meta)
        self.alpha, self.name = alpha, name
        self.recenter = bool(meta.get("total_recenter"))

    def make(self, target, data):
        return Ridge(alpha=self.alpha)


class RidgeCV(Base):
    """Ridge with the penalty chosen on the last 20% of the training games (time order kept)."""
    name = "ridge (tuned)"

    def __init__(self, meta, drop=()):
        super().__init__(meta)
        self.drop = set(drop)

    def feats(self, target):
        return [c for c in super().feats(target) if c not in self.drop]

    def make(self, target, data):
        f = self.feats(target)
        a, b = _split(data)
        best = min(ALPHAS, key=lambda al: np.mean(np.abs(b[target] - Ridge(alpha=al).fit(a[f], a[target]).predict(b[f]))))
        return Ridge(alpha=best)


class GBM(Base):
    """Gradient-boosted trees with fixed, conservative settings (not tuned on test seasons)."""
    name = "boosted trees"

    def make(self, target, data):
        return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=3, min_samples_leaf=50,
                                             l2_regularization=1.0, random_state=0)


class Ensemble:
    """Average of other models' predictions; its spread is measured like the others'."""
    name = "ensemble"
    recenter = False

    def __init__(self, members):
        self.members = members

    def fit(self, train):
        a, b = _split(train)
        pb = [m.fit(a).predict(b) for m in self.members]           # members fitted on the first 80%...
        self.sd = {t: float(np.std(b[t] - np.mean([x[t] for x in pb], axis=0), ddof=1)) for t in ("MARGIN", "TOTAL")}
        for m in self.members:                                       # ...then refitted on everything
            m.fit(train)
        return self

    def predict(self, df):
        ps = [m.predict(df) for m in self.members]
        return {t: np.mean([p[t] for p in ps], axis=0) for t in ("MARGIN", "TOTAL")}


def lineup(meta, alpha):
    eff = Linear(meta, "basic efficiency", "efficiency")
    rcv = RidgeCV(meta)
    gbm = GBM(meta)
    return [
        Linear(meta, "season average", "season_avg"),
        eff,
        RidgeFixed(meta, alpha),
        rcv,
        gbm,
        Ensemble([Linear(meta, "basic efficiency", "efficiency"), RidgeCV(meta), GBM(meta)]),
    ]
