"""Prueba con cuotas reales: familias y estadística."""
import pytest

from ml.value_betting.real_odds_check import _mean_t, family


def test_familias_juntan_todas_las_lineas():
    assert family("FOULS_OU_23.5") == family("FOULS_OU_29.5") == "FOULS_OU"
    assert family("AH_-0.5") == family("AH_+1.5") == "AH"
    assert family("TEAM_OU_HOME_1.5") == "TEAM_OU_HOME"
    assert family("1X2") == "1X2" and family("DOUBLE_CHANCE") == "DOUBLE_CHANCE"


def test_media_y_t():
    m, t = _mean_t([0.5, 0.5, 0.5])
    assert m == pytest.approx(0.5) and t is None          # sin variación no hay t
    m, t = _mean_t([1.0, -1.0, 1.0, -1.0])
    assert m == 0 and t == 0
    m, t = _mean_t([0.2, 0.1, 0.3, 0.2])
    assert m == pytest.approx(0.2) and t > 2
    assert _mean_t([]) == (None, None)
