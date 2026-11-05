"""Plan del día (NBA): monto por ventaja, tope diario, diversificación, agregar sin tocar lo emitido, recuperación."""
from ml.value_betting.bankroll_plan import (
    MAX_PER_LINE, MIN_STAKE, Candidate, add_lines, as_candidate, day_budget_for, has_repeated_lines, line_family,
    recovery, settle_items, stake_for, summarize,
)


def cand(i, ev, game="N1", player=None, odds=1.9, market=None):
    market = market or (f"P{i}_PTS_20.5" if player else "TOTAL_220.5")
    return Candidate(kind="nba", ref_id=i, event=game, group=player, section="NBA jugadores" if player else "NBA",
                     league="NBA", home="A", away="B", kickoff="", market=market, selection="OVER",
                     player=player, bookmaker="Betano", odds=odds, probability=(1 + ev) / odds, implied=1 / odds,
                     ev=ev, validated=False)


def test_monto_segun_ventaja():
    assert stake_for(0.01) == MIN_STAKE
    assert stake_for(0.03) == 5000
    assert stake_for(0.06) == stake_for(0.12) == MAX_PER_LINE


def test_las_lineas_que_haya_sin_pasar_el_presupuesto():
    lines = [cand(i, 0.08, game=f"N{i}") for i in range(6)]   # 6 x 10.000 = 60.000 pedidos
    new = add_lines(lines, 30000)
    assert sum(i["stake"] for i in new) <= 30000
    assert all(i["stake"] >= MIN_STAKE and i["stake"] % 1000 == 0 for i in new)
    one = add_lines([cand(1, 0.02)], 30000)
    assert len(one) == 1 and one[0]["stake"] < 30000                         # una línea floja no se infla


def test_diversificacion():
    lines = [cand(1, 0.05, player="P9"), cand(2, 0.04, player="P9"),      # mismo jugador
             cand(3, 0.05, game="N2", player="P1"), cand(4, 0.04, game="N2", player="P2"),
             cand(5, 0.03, game="N2", player="P3")]                        # 3 del mismo partido
    got = {i["ref_id"] for i in add_lines(lines, 30000)}
    assert got == {1, 3, 4}


def test_lineas_casi_iguales_del_mismo_partido_no_se_repiten():
    lines = [cand(1, 0.046, market="TOTAL_234.5"), cand(2, 0.045, market="TOTAL_233.5"),
             cand(3, 0.03, market="SPREAD_-5.5"), cand(4, 0.02, market="ML")]
    got = add_lines(lines, 30000)
    assert {i["ref_id"] for i in got} == {1, 3}                              # la de más ventaja de cada mercado
    assert line_family("SPREAD_-5.5") == line_family("ML") != line_family("TOTAL_233.5")
    assert has_repeated_lines([{"event": "N1", "market": "TOTAL_233.5"}, {"event": "N1", "market": "TOTAL_234.5"}])
    assert not has_repeated_lines(got)
    rebuilt = add_lines([as_candidate(i) for i in got], 30000)
    assert [i["ref_id"] for i in rebuilt] == [1, 3]


def test_agregar_sin_tocar_lo_emitido():
    first = add_lines([cand(1, 0.08, game="N1")], 30000)
    later = add_lines([cand(1, 0.08, game="N1"), cand(2, 0.08, game="N2"), cand(3, 0.08, game="N3"),
                       cand(4, 0.08, game="N4")], 30000, first)
    assert 1 not in {i["ref_id"] for i in later}                            # no se repite
    assert first[0]["stake"] == 10000                                       # lo emitido no cambia
    assert sum(i["stake"] for i in first + later) <= 30000


def test_freno_y_recuperacion_sin_subir_montos():
    assert day_budget_for(30000, -60000) == (15000, True)
    assert day_budget_for(30000, -10000) == (30000, False)                  # perder no sube el presupuesto
    assert recovery(-10000, 2500) == {"deficit": 10000, "days_at_today_rate": 4}
    assert recovery(5000, 2500) is None


def test_liquidacion_y_resumen():
    items = add_lines([cand(1, 0.06, game="N1", odds=2.0), cand(2, 0.06, game="N2", odds=1.5)], 30000)
    profit, won, lost, pending = settle_items(items, {("nba", 1): True, ("nba", 2): False})
    assert (won, lost, pending) == (1, 1, 0) and profit == 10000 * 1.0 - 10000
    assert settle_items(items, {("nba", 1): "VOID"}) == (0.0, 0, 0, 1)     # anulada: ni gana ni pierde
    s = summarize(items, 30000, 30000, False)
    assert s["total_stake"] == 20000 and s["potential_return"] == 10000 * 2.0 + 10000 * 1.5
