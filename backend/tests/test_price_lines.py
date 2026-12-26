"""Picks por precio: regla, una por familia, muy probables, a prueba y cuándo se detiene."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from app.core.config import Settings
from app.models import Prediction
from ml.value_betting.extra_lines import EXTRA_STAKE, choose, extra_lines
from ml.value_betting.market import remove_margin
from ml.value_betting.price_lines import (
    ALL, PROBABLE_STAKE, TRIAL_MAX_STAKE, PricedLine, one_per_match_family, price_lines, priced_lines, probable_line, summarize, trial_open,
)

S = Settings(allowed_bookmakers="Betano,Bwin")
NOW = datetime.now(timezone.utc)


def book(b, over, under):
    return [NS(bookmaker=b, selection="OVER", odds_value=over), NS(bookmaker=b, selection="UNDER", odds_value=under)]


def others(over, under):
    return book("Otra", over, under) + book("Tercera", over, under)


def lines(odds):
    return price_lines(priced_lines(NS(id=1), lambda m: odds.get(m, []), S), S, NOW)


def test_potencia_favorece_al_favorito_y_suma_uno():
    p, q = remove_margin([1 / 1.5, 1 / 2.5], "power"), remove_margin([1 / 1.5, 1 / 2.5])
    assert sum(p) == pytest.approx(1) and p[0] > q[0]
    assert remove_margin([0.5, 0.5], "power") == [0.5, 0.5]


def test_solo_si_paga_mas_que_las_demas_casas():
    got = lines({"CARDS_OU_4.5": book("Betano", 2.3, 1.65) + others(2.7, 1.45)})
    assert [(p.market, p.selection, p.bookmaker) for p in got] == [("CARDS_OU_4.5", "UNDER", "Betano")]
    assert float(got[0].kelly_fraction) <= TRIAL_MAX_STAKE and not got[0].is_pick_of_day
    assert lines({"CARDS_OU_4.5": book("Betano", 2.5, 1.50) + others(2.5, 1.50)}) == []
    assert lines({"CARDS_OU_4.5": book("Betano", 2.3, 1.65) + book("Otra", 2.7, 1.45)}) == []   # una sola referencia no basta
    assert lines({"CARDS_OU_4.5": book("Betano", 1.2, 1.95) + others(5.0, 1.15)}) == []   # > 20 %: error


def test_vale_para_handicap_y_goles_de_equipo():
    ah = [NS(bookmaker=b, selection=s, odds_value=o) for b, h, a in (("Betano", 1.75, 2.2), ("Otra", 1.6, 2.3), ("Tercera", 1.6, 2.3))
          for s, o in (("HOME", h), ("AWAY", a))]
    got = lines({"AH_-0.5": ah, "TEAM_OU_HOME_1.5": book("Betano", 2.3, 1.65) + others(2.7, 1.45)})
    assert {p.market for p in got} == {"AH_-0.5", "TEAM_OU_HOME_1.5"}


def test_una_por_familia():
    got = lines({"CARDS_OU_3.5": book("Betano", 2.3, 1.62) + others(2.7, 1.45),
                 "CARDS_OU_4.5": book("Betano", 2.3, 1.65) + others(2.7, 1.45)})
    assert [p.market for p in got] == ["CARDS_OU_4.5"]


def pl(market, odds, fair, match=1):
    return PricedLine(match, market, "OVER", "Betano", odds, fair)


def test_muy_probable_exige_60_y_pagar_lo_justo():
    assert probable_line([pl("OU_1.5", 1.60, 0.629)], S, NOW).model_version == S.mixed_model_version
    assert probable_line([pl("OU_1.5", 1.60, 0.629)], S, NOW).kelly_fraction == PROBABLE_STAKE
    assert probable_line([pl("OU_1.5", 1.60, 0.62)], S, NOW) is None      # paga menos de lo justo
    assert probable_line([pl("OU_1.5", 1.80, 0.557)], S, NOW) is None     # menos de 60 %
    assert probable_line([pl("OU_1.5", 1.60, 0.65)], S, NOW) is None      # +4 %: eso es un pick por precio


def test_a_prueba_la_mejor_pagada_y_nunca_lejos_de_lo_justo():
    got = extra_lines([pl("OU_1.5", 1.50, 0.64), pl("OU_2.5", 1.90, 0.52), pl("CORNERS_OU_9.5", 1.8, 0.53),
                       pl("CARDS_OU_4.5", 1.8, 0.555)], S, NOW)
    assert [(p.market, float(p.kelly_fraction)) for p in got] == [("OU_2.5", EXTRA_STAKE)]
    pool = [extra_lines([pl("OU_2.5", 1.9, f, m)], S, NOW)[0] for m, f in ((1, .52), (2, .525), (3, .523))]
    assert [p.match_id for p in choose(pool, [], 2)] == [2, 3]
    assert [p.match_id for p in choose(pool, [pool[1]], 2)] == [3]


def pred(i, market="CARDS_OU_4.5", win=True, pick=True, match=None):
    return Prediction(id=i, match_id=match or i, market=market, selection="UNDER", bookmaker="Betano",
                      bookmaker_odds=1.6, is_win=win, is_pick_of_day=pick)


def test_cuenta_una_por_partido_y_familia_y_prefiere_la_emitida():
    got = one_per_match_family([pred(1, match=9, pick=False), pred(2, "CARDS_OU_3.5", match=9),
                                pred(3, "CORNERS_OU_9.5", match=9, pick=False)])
    assert {p.id for p in got} == {2, 3}


def test_se_detiene_si_va_claramente_en_contra():
    c = summarize("CARDS_OU", [pred(1), pred(2, win=False)], {1: 0.65, 2: 0.65})
    assert c.n == 2 and c.won == 1 and c.roi == pytest.approx(-0.2) and c.clv == pytest.approx(0.04)
    assert trial_open("CARDS_OU", {}) and trial_open("AH", {"CARDS_OU": c}) and not trial_open("EXACT_SCORE", {})
    mal = summarize("CARDS_OU", [pred(i, win=i % 4 == 0) for i in range(60)], {})
    assert mal.verdict == "EN_CONTRA" and not trial_open("CARDS_OU", {"CARDS_OU": mal}) and trial_open("AH", {"CARDS_OU": mal})
    assert not trial_open("AH", {ALL: mal})
    cien = summarize("CARDS_OU", [pred(i, win=i % 3 != 0) for i in range(100)], {})
    assert trial_open("CARDS_OU", {"CARDS_OU": cien})      # llegar a 100 no la apaga
