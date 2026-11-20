"""Picks NBA por rango de cuota y probabilidad anclada de las líneas alternativas."""
from types import SimpleNamespace

from app.api.nba import odds_range_lines
from ml.nba.alt_lines import anchored_probability, implied_mean, main_lines
from ml.nba.props import prob_over


def ev(i, market, sel, odds, fair, book="Betano", game="G1"):
    return SimpleNamespace(id=i, game_id=game, market=market, selection=sel, best_odds=odds, best_bookmaker=book,
                           market_fair_probability=fair)


def allowed(book):
    return book in ("Betano", "Bwin")


def test_rango_de_cuota_y_sin_repetir_lineas():
    evals = [ev(1, "TOTAL_210.5", "OVER", 1.35, 0.71), ev(2, "TOTAL_211.5", "OVER", 1.40, 0.68),   # mismo total
             ev(3, "SPREAD_-9.5", "HOME", 1.45, 0.66), ev(4, "ML", "HOME", 1.20, 0.80),           # ML fuera de rango
             ev(5, "TOTAL_215.5", "OVER", 1.42, 0.67, book="DraftKings"),                          # otra casa
             ev(6, "TOTAL_200.5", "OVER", 1.38, None)]                                              # sin precio justo
    got = odds_range_lines(evals, 1.30, 1.50, allowed)
    assert [e.id for e, _ in got] == [1, 3]


def test_una_linea_por_jugador():
    evals = [ev(1, "P7_PTS_14.5", "OVER", 1.40, 0.70), ev(2, "P7_PTS_15.5", "OVER", 1.48, 0.66),
             ev(3, "P8_REB_5.5", "OVER", 1.33, 0.72)]
    assert [e.id for e, _ in odds_range_lines(evals, 1.30, 1.50, allowed)] == [3, 1]


def test_probabilidad_anclada_respeta_el_mercado():
    alpha = 0.05
    mu = implied_mean(18.5, 0.5, alpha)
    assert abs(prob_over(mu, 18.5, alpha) - 0.5) < 1e-6
    # En la principal da el precio justo; más abajo, más probable; nunca al revés.
    assert abs(anchored_probability(18.5, 0.5, 18.5, "OVER", alpha) - 0.5) < 1e-6
    p14 = anchored_probability(18.5, 0.5, 14.5, "OVER", alpha)
    assert 0.5 < p14 < 0.95
    assert anchored_probability(18.5, 0.5, 14.5, "UNDER", alpha) == 1 - p14
    assert anchored_probability(18.5, 0.6, 14.5, "OVER", alpha) > p14


def test_linea_principal_mas_pareja():
    evals = [ev(1, "P7_PTS_18.5", "OVER", 1.9, 0.52), ev(2, "P7_PTS_20.5", "UNDER", 1.6, 0.62),
             ev(3, "P7_PTS_14.5", "OVER", 1.4, None)]
    assert main_lines(evals) == {("G1", 7, "PTS"): (18.5, 0.52)}


def test_elegible_primero_aunque_sea_menos_probable():
    evals = [ev(1, "TOTAL_210.5", "OVER", 1.80, 0.58), ev(2, "TOTAL_212.5", "OVER", 1.95, 0.53)]
    assert [e.id for e, _ in odds_range_lines(evals, 1.5, 2.0, allowed)] == [1]
    assert [e.id for e, _ in odds_range_lines(evals, 1.5, 2.0, allowed, first=lambda e: e.id == 2)] == [2]
