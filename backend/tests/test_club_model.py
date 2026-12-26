"""Modelo de clubes: mismas variables al entrenar y en vivo, sin mirar el futuro."""
import numpy as np
import pandas as pd
import pytest

from ml.features.club_model import CLUB_FEATURES, STATS, ClubState
from ml.serving.predict import floor_probabilities


def frame(n=120, seed=0):
    rng = np.random.default_rng(seed)
    teams = [f"t{i}" for i in range(6)]
    rows = []
    for i in range(n):
        h, a = rng.choice(teams, 2, replace=False)
        rows.append({"Division": "E0", "MatchDate": pd.Timestamp("2024-08-01") + pd.Timedelta(days=i), "home_key": h, "away_key": a,
                     **{c: float(rng.integers(0, 9)) for cols in STATS.values() for c in cols}})
    return pd.DataFrame(rows)


def test_las_medias_coinciden_con_pandas_y_no_usan_el_propio_partido():
    df = frame()
    df.loc[100, ["HomeShots", "AwayShots"]] = np.nan      # un dato ausente no mueve la media
    rows = list(df.itertuples(index=False))
    state = ClubState()
    state.advance(rows, until=df.MatchDate[110])
    r = rows[110]
    f = state.features("E0", r.home_key, r.away_key, r.MatchDate)
    past = df.iloc[:110]
    own = pd.Series(np.where(past.home_key == r.home_key, past.HomeShots, past.AwayShots))[
        ((past.home_key == r.home_key) | (past.away_key == r.home_key)).to_numpy()]
    assert f["H_f_sh_10"] == pytest.approx(own.ewm(span=10, ignore_na=True).mean().iloc[-1])
    assert f["L_g_Home"] == pytest.approx(past.FTHome.mean())
    assert set(CLUB_FEATURES) <= set(f)


def test_ningun_resultado_es_imposible():
    p = floor_probabilities((0.0, 0.3, 0.7))
    assert min(p) > 0.009 and sum(p) == pytest.approx(1)
