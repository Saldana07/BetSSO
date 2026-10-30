import pytest

from ml.features.poisson_xg import extended_market_probabilities, market_probabilities


@pytest.fixture
def probs():
    return extended_market_probabilities(1.5, 1.1)


def test_incluye_los_mercados_basicos_sin_cambiarlos(probs):
    base = market_probabilities(1.5, 1.1)
    for k, v in base.items():
        assert probs[k] == pytest.approx(v)


def test_over_under_es_monotono_en_la_linea(probs):
    overs = [probs[f"OU_{l}_OVER"] for l in (0.5, 1.5, 2.5, 3.5, 4.5)]
    assert overs == sorted(overs, reverse=True)
    for l in (0.5, 1.5, 2.5, 3.5, 4.5):
        assert probs[f"OU_{l}_OVER"] + probs[f"OU_{l}_UNDER"] == pytest.approx(1.0)


def test_totales_por_equipo_coherentes_con_lambda(probs):
    # Con λ_local=1.5 > λ_visitante=1.1, el local debe superar 1.5 con más probabilidad.
    assert probs["TEAM_OU_HOME_1.5_OVER"] > probs["TEAM_OU_AWAY_1.5_OVER"]
    assert probs["TEAM_OU_HOME_0.5_OVER"] + probs["TEAM_OU_HOME_0.5_UNDER"] == pytest.approx(1.0)


def test_handicap_equivale_a_mercados_conocidos(probs):
    # Local -0.5 = victoria local; local +0.5 = local o empate (doble oportunidad 1X).
    assert probs["AH_-0.5_HOME"] == pytest.approx(probs["1X2_HOME"], abs=1e-9)
    assert probs["AH_+0.5_HOME"] == pytest.approx(probs["DOUBLE_CHANCE_1X"], abs=1e-9)
    assert probs["AH_-1.5_HOME"] < probs["AH_-0.5_HOME"]      # cubrir -1.5 es más difícil
    assert probs["AH_-1.5_HOME"] + probs["AH_-1.5_AWAY"] == pytest.approx(1.0)


def test_marcadores_exactos_suman_casi_uno(probs):
    total = sum(v for k, v in probs.items() if k.startswith("EXACT_SCORE_"))
    assert 0.9 < total <= 1.0  # 0-4 goles por equipo cubre la gran mayoría de la masa
    assert probs["EXACT_SCORE_1-1"] > probs["EXACT_SCORE_4-4"]


def test_coherencia_con_clasificador_1x2():
    # Bloque 3: Test: P(AH -1.5 local) <= P(1X2 local) y P(AH +1.5 local) >= P(doble oportunidad 1X)
    test_cases = [
        (0.60, 0.25, 0.15),
        (0.20, 0.30, 0.50),
        (0.10, 0.80, 0.10),
        (0.44, 0.28, 0.28),
    ]
    for target in test_cases:
        p_h, p_d, p_a = target
        p = extended_market_probabilities(1.5, 1.1, classifier_1x2=(p_h, p_d, p_a))

        assert p["1X2_HOME"] == pytest.approx(p_h, abs=1e-7)
        assert p["1X2_DRAW"] == pytest.approx(p_d, abs=1e-7)
        assert p["1X2_AWAY"] == pytest.approx(p_a, abs=1e-7)
        assert p["DOUBLE_CHANCE_1X"] == pytest.approx(p_h + p_d, abs=1e-7)
        assert p["DOUBLE_CHANCE_X2"] == pytest.approx(p_d + p_a, abs=1e-7)
        assert p["DOUBLE_CHANCE_12"] == pytest.approx(p_h + p_a, abs=1e-7)

        # Reglas fundamentales de consistencia:
        assert p["AH_-1.5_HOME"] <= p["1X2_HOME"] + 1e-9
        assert p["AH_+1.5_HOME"] >= p["DOUBLE_CHANCE_1X"] - 1e-9
        assert p["AH_-0.5_HOME"] == pytest.approx(p["1X2_HOME"], abs=1e-9)
        assert p["AH_+0.5_HOME"] == pytest.approx(p["DOUBLE_CHANCE_1X"], abs=1e-9)

