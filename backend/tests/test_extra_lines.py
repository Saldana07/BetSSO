"""Goles, córners y faltas a prueba."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

from app.core.config import Settings
from ml.value_betting.extra_lines import EXTRA_STAKE, choose, extra_lines

S = Settings(allowed_bookmakers="Betano,Bwin")
NOW = datetime.now(timezone.utc)


def ev(market, model, house, odds, book="Betano", match=1, sel="OVER"):
    return NS(match_id=match, market=market, selection=sel, model_probability=model, market_fair_probability=house,
              best_odds=odds, best_bookmaker=book)


def test_una_por_familia_entre_150_y_200():
    got = extra_lines([
        ev("OU_2.5", 0.55, 0.55, 1.80), ev("OU_1.5", 0.80, 0.78, 1.25),     # 1.25: nunca
        ev("OU_3.5", 0.60, 0.58, 1.60, sel="UNDER"),
        ev("CORNERS_OU_9.5", 0.62, 0.60, 1.55), ev("CORNERS_OU_8.5", 0.70, 0.70, 1.55, book="Bet365"),
        ev("CARDS_OU_4.5", 0.70, 0.60, 1.60),                               # tarjetas: van por su lado
        ev("FOULS_OU_23.5", 0.5, None, 1.90)], S, NOW)
    assert sorted((p.market, p.selection) for p in got) == [("CORNERS_OU_9.5", "OVER"), ("OU_3.5", "UNDER")]
    assert all(float(p.kelly_fraction) == EXTRA_STAKE and not p.is_pick_of_day for p in got)


def test_elige_las_mas_probables_sin_repetir():
    pool = [p for m, pr in ((1, .70), (2, .60), (3, .65)) for p in extra_lines([ev("OU_2.5", pr, pr, 1.6, match=m)], S, NOW)]
    issued = [extra_lines([ev("OU_2.5", .5, .5, 1.9, match=3)], S, NOW)[0]]
    assert [p.match_id for p in choose(pool, issued, 2)] == [1]
    assert [p.match_id for p in choose(pool, [], 2)] == [1, 3]
