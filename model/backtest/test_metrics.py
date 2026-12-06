"""Run: python -m pytest model/backtest -q"""
import numpy as np
import pandas as pd
import pytest

import metrics as X
import run as R


def test_odds_math():
    assert X.american_to_decimal(-110) == pytest.approx(1.9091, abs=1e-4)
    assert X.american_to_decimal(150) == pytest.approx(2.5)
    assert X.no_vig(-110, -110) == pytest.approx(0.5)
    assert X.no_vig(-150, 130) > 0.5
    assert X.no_vig(None, -110) == 0.5


def test_scores():
    assert X.brier([0.5, 0.5], [1, 0]) == pytest.approx(0.25)
    assert X.log_loss([0.5], [1]) == pytest.approx(np.log(2))
    assert X.mae([1, 2], [2, 4]) == pytest.approx(1.5)


def test_bets_drawdown_and_pushes():
    prof = X.bet_results(None, [-110, -110, -110, 150], [1, 0, 0.5, 0])
    assert list(np.round(prof, 4)) == [0.9091, -1.0, 0.0, -1.0]
    assert X.max_drawdown(np.array([1, -1, -1, 2, -3])) == pytest.approx(3)


def test_bootstrap_is_reproducible():
    v = np.random.default_rng(1).normal(size=200)
    assert X.bootstrap_ci(v) == X.bootstrap_ci(v)


def test_recenter_uses_only_earlier_dates():
    df = pd.DataFrame({"date": pd.to_datetime(["2026-01-01"] * 40 + ["2026-01-02"] * 2),
                       "TOTAL": [200.0] * 40 + [999.0, 999.0]})
    shift = R.recenter_shift(df, np.full(42, 190.0), window=60)
    assert shift[-1] == pytest.approx(10.0)       # same-day results (999) are never used
    assert shift[0] == 0.0                         # nothing before the first date


def test_grading_never_uses_the_result_for_the_probability():
    r = pd.DataFrame({"date": pd.to_datetime(["2026-01-01"]), "MARGIN": [10.0], "TOTAL": [230.0],
                      "home_spread": [-5.0], "total_line": [225.0], "pred_margin": [5.0], "pred_total": [225.0],
                      "sd_margin": [12.0], "sd_total": [18.0], "price_home": [-110], "price_away": [-110],
                      "price_over": [-110], "price_under": [-110]})
    g = R.grade_market(r, "spread", "nba")
    assert g.p_model.iloc[0] == pytest.approx(0.5)  # model exactly on the line
    assert g.y.iloc[0] == 1.0
