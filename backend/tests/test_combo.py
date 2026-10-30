"""Combinada recomendada: reglas de armado, modelo de forma y liquidación."""
import pandas as pd
import pytest

from jobs.combo_update import combo_outcome
from ml.form.combo import Leg, best_combo, candidate_legs, leg_ok
from ml.form.football import FormParams, FormRatings
from ml.form.nba_players import PlayerFormParams, add_form


def leg(event, odds, prob, book="Betano", market="1X2", sel="HOME"):
    return Leg(event, market, sel, book, odds, prob)


def test_leg_rules():
    assert leg_ok(leg(1, 1.80, 0.60))                 # +8%
    assert not leg_ok(leg(1, 1.80, 0.56))             # +0.8%: poca ventaja
    assert not leg_ok(leg(1, 2.50, 0.50))             # cuota fuera de 1.25-2.20
    assert not leg_ok(leg(1, 1.30, 0.45))             # probabilidad menor al 50%
    assert not leg_ok(leg(1, 2.00, 0.70))             # +40%: sospechosa
    assert not leg_ok(leg(1, 1.60, 0.70))             # +12%: el modelo se aleja demasiado de la casa


def test_one_leg_per_match_and_bookmaker():
    legs = [leg(1, 1.80, 0.60), leg(1, 1.75, 0.62, sel="AWAY"), leg(1, 1.75, 0.61, book="Bwin")]
    got = candidate_legs(legs)
    assert len(got) == 2                              # una por partido y casa
    assert {(l.bookmaker, l.selection) for l in got} == {("Betano", "AWAY"), ("Bwin", "HOME")}


def test_combo_needs_two_matches_in_the_same_bookmaker():
    assert best_combo([leg(1, 1.80, 0.60), leg(1, 1.70, 0.65, sel="DRAW")]) is None
    assert best_combo([leg(1, 1.80, 0.60), leg(2, 1.80, 0.60, book="Bwin")]) is None
    c = best_combo([leg(1, 1.80, 0.60), leg(2, 1.70, 0.63), leg(3, 1.60, 0.66)])
    assert c is not None and {l.event for l in c.legs} == {2, 3}   # la pareja más probable (las tres: < 25 %)
    assert c.bookmaker == "Betano"
    assert c.odds == pytest.approx(1.70 * 1.60)
    assert c.prob == pytest.approx(0.63 * 0.66)


def test_combo_prefers_the_most_likely():
    legs = [leg(1, 1.40, 0.75), leg(2, 1.45, 0.73), leg(3, 2.00, 0.53), leg(4, 2.05, 0.52)]
    c = best_combo(legs)
    assert {l.event for l in c.legs} == {1, 2}       # la más probable, no la de más ventaja


def test_combo_respects_total_odds_cap():
    legs = [leg(i, 2.10, 0.52) for i in range(3)]     # 2.1³ = 9.26 > 6: solo de a dos
    c = best_combo(legs)
    assert c is not None and len(c.legs) == 2


def test_form_ratings_follow_a_scoring_run():
    r = FormRatings(FormParams(slow=0.01, fast=0.2, mix=1.0))
    for _ in range(10):
        r.update("L", "A", "B", 3, 0)
    lam_a, lam_b = r.expected_goals("L", "A", "B")
    assert lam_a > lam_b
    note = r.form_note("A")
    assert note["last5"] == "GGGGG" and note["attack_trend"] > 0    # la racha va por encima del historial
    probs = r.market_probabilities("L", "A", "B")
    assert probs["1X2_HOME"] > probs["1X2_AWAY"]
    assert probs["DOUBLE_CHANCE_1X"] == pytest.approx(probs["1X2_HOME"] + probs["1X2_DRAW"])


def test_history_only_ignores_the_run():
    hist, run = FormRatings(FormParams(slow=0.01, fast=0.3, mix=0.0)), FormRatings(FormParams(slow=0.01, fast=0.3, mix=1.0))
    for r in (hist, run):
        for _ in range(5):
            r.update("L", "A", "B", 4, 0)
    assert run.expected_goals("L", "A", "B")[0] > hist.expected_goals("L", "A", "B")[0]


def test_player_projection_uses_only_previous_games():
    df = pd.DataFrame({"player_id": [1] * 12, "pts": [10] * 11 + [40], "reb": [5] * 12, "ast": [2] * 12,
                       "fg3m": [1] * 12})
    f = add_form(df, PlayerFormParams(hl_fast=2, hl_slow=20, mix=0.5, min_games=10))
    assert f["mu_pts"].iloc[11] == pytest.approx(10)   # el partido de 40 no se ve a sí mismo
    assert f["mu_pts"].iloc[:10].isna().all()           # sin 10 partidos previos no proyecta
    after = add_form(df, PlayerFormParams(hl_fast=2, hl_slow=20, mix=0.5, min_games=10), shift=False)
    assert after["mu_pts"].iloc[11] > 10                # para el próximo partido sí cuenta
    assert f["mu_pra"].iloc[11] == pytest.approx(17)


def test_combo_outcome():
    assert combo_outcome([("WON", 1.8), ("LOST", 1.7)]) == ("LOST", -1.0)
    assert combo_outcome([("LOST", 1.8), (None, 1.7)]) == ("LOST", -1.0)   # una perdida basta
    assert combo_outcome([("WON", 1.8), (None, 1.7)]) == (None, None)
    result, profit = combo_outcome([("WON", 1.8), ("VOID", 1.7), ("WON", 1.5)])
    assert result == "WON" and profit == pytest.approx(1.8 * 1.5 - 1)      # la anulada sale de la cuota
    assert combo_outcome([("VOID", 1.8), ("VOID", 1.7)]) == ("VOID", 0.0)
