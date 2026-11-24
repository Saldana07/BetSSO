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
    assert not is_mixed(0.85, 0.80, 1.49, S)      # nunca por debajo de 1.50
    assert is_mixed(0.66, 0.64, 1.50, S)
    assert is_mixed(0.66, 0.60, 1.60, S) and not is_mixed(0.60, 0.60, 1.60, S)
    assert not is_mixed(0.66, 0.68, 1.60, S)
    assert not is_mixed(0.9, 0.9, 1.10, S) and not is_mixed(0.7, 0.4, 2.30, S)


def test_una_por_partido_y_solo_tus_casas():
    now = datetime.now(timezone.utc)
    got = mixed_lines([ev(0.66, 0.60, 1.60), ev(0.78, 0.62, 1.55, market="OU_2.5"), ev(0.9, 0.9, 1.55, "Bet365"),
                       ev(0.8, None, 1.6)], S, now)
    assert [p.market for p in got] == ["OU_2.5"] and abs(got[0].model_probability - 0.70) < 1e-9
    assert mixed_lines([ev(0.5, 0.5, 1.9)], S, now) == []
