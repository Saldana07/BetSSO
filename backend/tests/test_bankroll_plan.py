"""Plan del día: reparto del presupuesto, topes y freno mensual."""
from ml.value_betting.bankroll_plan import Candidate, build_plan, settle_items


def cand(i, ev, validated=True, event=None, odds=1.8):
    return Candidate(kind="futbol", ref_id=i, event=event or f"F{i}", section="Europa" if validated else "Colombia",
                     league="L", home="A", away="B", kickoff="", market="1X2", selection="HOME", player=None,
                     bookmaker="Betano", odds=odds, probability=(1 + ev) / odds, implied=1 / odds, ev=ev,
                     validated=validated)


def test_nunca_pasa_el_presupuesto_y_maximo_tres():
    plan = build_plan([cand(i, 0.08) for i in range(5)], 30000, 0)
    assert len(plan["items"]) == 3
    assert plan["total_stake"] <= 30000
    assert all(i["stake"] % 1000 == 0 for i in plan["items"])


def test_stake_por_ventaja_y_experimentales_con_tope():
    plan = build_plan([cand(1, 0.07), cand(2, 0.07, validated=False)], 30000, 0)
    units = {i["ref_id"]: i["units"] for i in plan["items"]}
    assert units == {1: 3, 2: 2}                       # el experimental no pasa de 2 unidades
    assert plan["items"][0]["ref_id"] == 1             # primero el validado
    assert plan["total_stake"] == 25000                # 5 unidades de 5.000


def test_un_partido_una_apuesta():
    plan = build_plan([cand(1, 0.05, event="F9"), cand(2, 0.04, event="F9")], 30000, 0)
    assert len(plan["items"]) == 1


def test_freno_mensual_y_sin_picks():
    assert build_plan([cand(1, 0.08)], 30000, -60000)["day_budget"] == 15000   # modo prudente
    empty = build_plan([], 30000, 0)
    assert empty["items"] == [] and empty["total_stake"] == 0


def test_liquidacion():
    plan = build_plan([cand(1, 0.08, odds=2.0), cand(2, 0.08, odds=1.5)], 30000, 0)
    profit, won, pending = settle_items(plan["items"], {("futbol", 1): True, ("futbol", 2): False})
    s1, s2 = (i["stake"] for i in plan["items"])
    assert won == 1 and pending == 0 and profit == s1 * 1.0 - s2
