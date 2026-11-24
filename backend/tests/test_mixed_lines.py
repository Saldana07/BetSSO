"""Picks mixtos: modelo + casa de acuerdo."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

from app.core.config import Settings
from ml.value_betting.mixed_lines import is_mixed, mixed_lines

S = Settings(allowed_bookmakers="Betano,Bwin")


def ev(model, house, odds, book="Betano", market="OU_1.5"):
    return NS(match_id=1, market=market, selection="OVER", model_probability=model, market_fair_probability=house,
              best_odds=odds, best_bookmaker=book)


def test_regla():
    assert is_mixed(0.75, 0.72, 1.30, S)
    assert not is_mixed(0.80, 0.65, 1.30, S) and not is_mixed(0.65, 0.75, 1.30, S)   # tienen que estar de acuerdo
    assert is_mixed(0.66, 0.60, 1.60, S) and not is_mixed(0.60, 0.60, 1.60, S)
    assert not is_mixed(0.66, 0.68, 1.60, S)
    assert not is_mixed(0.9, 0.9, 1.10, S) and not is_mixed(0.7, 0.4, 2.30, S)


def test_una_por_partido_y_solo_tus_casas():
    now = datetime.now(timezone.utc)
    got = mixed_lines([ev(0.72, 0.71, 1.30), ev(0.78, 0.74, 1.28, market="OU_2.5"), ev(0.9, 0.9, 1.28, "Bet365"),
                       ev(0.8, None, 1.3)], S, now)
    assert [p.market for p in got] == ["OU_2.5"] and abs(got[0].model_probability - 0.76) < 1e-9
    assert mixed_lines([ev(0.5, 0.5, 1.9)], S, now) == []
