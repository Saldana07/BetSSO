"""Líneas por precio: regla, una por familia, y cuándo termina la prueba."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from app.core.config import Settings
from app.models import Prediction
from ml.value_betting.price_lines import TRIAL_MAX_STAKE, one_per_match_family, price_lines, summarize, trial_open

S = Settings(allowed_bookmakers="Betano,Bwin")


def book(b, over, under):
    return [NS(bookmaker=b, selection="OVER", odds_value=over), NS(bookmaker=b, selection="UNDER", odds_value=under)]


def lines(odds):
    return price_lines(NS(id=1), list(odds), lambda m: odds.get(m, []), S, datetime.now(timezone.utc))


def test_solo_si_paga_mas_que_las_demas_casas():
    got = lines({"CARDS_OU_4.5": book("Betano", 2.3, 1.65) + book("Otra", 2.7, 1.45)})
    assert [(p.market, p.selection, p.bookmaker) for p in got] == [("CARDS_OU_4.5", "UNDER", "Betano")]
    assert float(got[0].kelly_fraction) <= TRIAL_MAX_STAKE and not got[0].is_pick_of_day
    assert lines({"CARDS_OU_4.5": book("Betano", 2.5, 1.50) + book("Otra", 2.5, 1.50)}) == []
    assert lines({"CARDS_OU_4.5": book("Betano", 2.3, 1.60)}) == []           # sin otra casa no hay precio justo
    assert lines({"CARDS_OU_4.5": book("Betano", 1.2, 1.95) + book("Otra", 5.0, 1.15)}) == []   # > 20 %: error


def test_una_por_familia():
    got = lines({"CARDS_OU_3.5": book("Betano", 2.3, 1.62) + book("Otra", 2.7, 1.45),
                 "CARDS_OU_4.5": book("Betano", 2.3, 1.65) + book("Otra", 2.7, 1.45)})
    assert [p.market for p in got] == ["CARDS_OU_4.5"]


def pred(i, market="CARDS_OU_4.5", win=True, pick=True, match=None):
    return Prediction(id=i, match_id=match or i, market=market, selection="UNDER", bookmaker="Betano",
                      bookmaker_odds=1.6, is_win=win, is_pick_of_day=pick)


def test_cuenta_una_por_partido_y_familia_y_prefiere_la_emitida():
    got = one_per_match_family([pred(1, match=9, pick=False), pred(2, "CARDS_OU_3.5", match=9),
                                pred(3, "CORNERS_OU_9.5", match=9, pick=False)])
    assert {p.id for p in got} == {2, 3}


def test_resumen_y_fin_de_la_prueba():
    c = summarize("CARDS_OU", [pred(1), pred(2, win=False)], {1: 0.65, 2: 0.65})
    assert c.n == 2 and c.won == 1 and c.roi == pytest.approx(-0.2) and c.clv == pytest.approx(0.04)
    assert trial_open("CARDS_OU", {}) and not trial_open("CORNERS_OU", {})
    assert trial_open("CARDS_OU", {"CARDS_OU": c})
    mal = summarize("CARDS_OU", [pred(i, win=i % 4 == 0) for i in range(60)], {})
    assert mal.verdict == "EN_CONTRA" and not trial_open("CARDS_OU", {"CARDS_OU": mal})
    cien = summarize("CARDS_OU", [pred(i, win=i % 3 != 0) for i in range(100)], {})
    assert not trial_open("CARDS_OU", {"CARDS_OU": cien})
