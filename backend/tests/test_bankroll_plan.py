"""Plan del día (NBA): topes por tipo de línea, cuota mínima, diversificación, lo apostado de verdad, recuperación."""
from ml.value_betting.bankroll_plan import (
    Candidate, add_lines, as_candidate, day_budget_for, effective, has_repeated_lines, line_family, min_odds,
    recovery, settle_items, summarize,
)


def cand(i, ev, game="N1", player=None, odds=1.9, market=None):
    market = market or (f"P{i}_PTS_20.5" if player else "TOTAL_220.5")
    return Candidate(kind="nba", ref_id=i, event=game, group=player, section="NBA jugadores" if player else "NBA",
                     league="NBA", home="A", away="B", kickoff="", market=market, selection="OVER",
                     player=player, bookmaker="Betano", odds=odds, probability=(1 + ev) / odds, implied=1 / odds,
                     ev=ev, validated=False)


def test_topes_por_tipo_de_linea():
    lines = [cand(i, 0.05, game=f"N{i}") for i in range(5)] + [cand(10 + i, 0.09, game=f"M{i}", player=f"P{i}") for i in range(4)]
    items = add_lines(lines, 30000)
    assert sum(1 for i in items if i["group"]) == 2 and sum(1 for i in items if not i["group"]) == 3
    assert sum(i["stake"] for i in items) == 19000
    assert {i["stake"] for i in items if i["group"]} == {2000} and {i["stake"] for i in items if not i["group"]} == {5000}


def test_modo_prudente_baja_los_montos():
    items = add_lines([cand(1, 0.05), cand(2, 0.05, game="N2", player="P1")], 15000, prudent=True)
    assert sorted(i["stake"] for i in items) == [1000, 3000]


def test_cuota_minima():
    assert min_odds(0.5145) == 1.99        # Brunson: a 1.65 ya no había ventaja
    item = add_lines([cand(1, 0.05, odds=2.0)], 30000)[0]
    assert item["min_odds"] < 2.0


def test_diversificacion():
    lines = [cand(1, 0.05, player="P9"), cand(2, 0.04, player="P9"),      # mismo jugador
             cand(3, 0.05, game="N2", market="TOTAL_220.5"), cand(4, 0.04, game="N2", market="ML"),
             cand(5, 0.03, game="N2", player="P3")]                        # 3 del mismo partido
    assert {i["ref_id"] for i in add_lines(lines, 30000)} == {1, 3, 4}


def test_lineas_casi_iguales_del_mismo_partido_no_se_repiten():
    lines = [cand(1, 0.046, market="TOTAL_234.5"), cand(2, 0.045, market="TOTAL_233.5"),
             cand(3, 0.03, market="SPREAD_-5.5"), cand(4, 0.02, market="ML")]
    got = add_lines(lines, 30000)
    assert {i["ref_id"] for i in got} == {1, 3}                              # la de más ventaja de cada mercado
    assert line_family("SPREAD_-5.5") == line_family("ML") != line_family("TOTAL_233.5")
    assert has_repeated_lines([{"event": "N1", "market": "TOTAL_233.5"}, {"event": "N1", "market": "TOTAL_234.5"}])
    assert not has_repeated_lines(got)
    assert [i["ref_id"] for i in add_lines([as_candidate(i) for i in got], 30000)] == [1, 3]


def test_agregar_sin_tocar_lo_emitido():
    first = add_lines([cand(1, 0.08, game="N1")], 30000)
    later = add_lines([cand(1, 0.08, game="N1"), cand(2, 0.08, game="N2"), cand(3, 0.08, game="N3"),
                       cand(4, 0.08, game="N4")], 30000, first)
    assert 1 not in {i["ref_id"] for i in later} and len(later) == 2        # 3 de equipos en total
    assert first[0]["stake"] == 5000


def test_freno_y_recuperacion_sin_subir_montos():
    assert day_budget_for(30000, -60000) == (15000, True)
    assert day_budget_for(30000, -10000) == (30000, False)                  # perder no sube el presupuesto
    assert recovery(-10000, 2500) == {"deficit": 10000, "days_at_today_rate": 4}
    assert recovery(5000, 2500) is None


def test_liquidacion_con_lo_apostado_de_verdad():
    items = add_lines([cand(1, 0.06, game="N1", odds=2.0), cand(2, 0.06, game="N2", odds=1.5), cand(3, 0.06, game="N3")], 30000)
    results = {("nba", 1): True, ("nba", 2): False, ("nba", 3): True}
    assert settle_items(items[:2], results)[:3] == (0.0, 1, 1)              # 5000*1 - 5000
    items[0]["real"] = {"stake": 3000, "odds": 1.65}                         # lo que de verdad apostó
    items[2]["real"] = {"stake": 0, "odds": 0}                              # no la apostó
    assert effective(items[0]) == (3000, 1.65)
    profit, won, lost, pending = settle_items(items, results)
    assert (won, lost, pending) == (1, 1, 0) and round(profit) == round(3000 * 0.65 - 5000)
    assert settle_items(items[:1], {("nba", 1): "VOID"}) == (0.0, 0, 0, 0)  # anulada: ni gana ni pierde
    assert summarize(items[:2], 30000, 30000, False)["total_stake"] == 10000
