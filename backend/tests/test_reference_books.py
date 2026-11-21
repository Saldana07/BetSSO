"""Casa de referencia (Bet365, solo fútbol) y tope de cuotas de noche."""
from datetime import datetime, timezone

from app.core.config import Settings
from ml.ingestion import api_usage, sync_odds


def test_referencia_solo_donde_no_hay_casa_del_usuario():
    s = Settings(allowed_bookmakers="Betano,Bwin", reference_bookmakers="Bet365")
    assert s.bookmaker_allowed("Betano") and not s.bookmaker_allowed("Bet365")
    assert s.is_reference("Bet365") and not s.is_reference("Betano") and not s.is_reference("Pinnacle")
    assert s.football_bookmaker_ok("Bet365") and not s.football_bookmaker_ok("1xBet")


def test_tope_de_noche(monkeypatch):
    monkeypatch.setattr(api_usage, "breakdown", lambda *a, **k: {"cuotas": 15})
    monkeypatch.setattr(api_usage, "used_today", lambda *a, **k: 20)
    monkeypatch.setattr(sync_odds, "settings", Settings(odds_daily_budget=70, odds_night_budget=20))
    noche = datetime(2026, 11, 21, 6, 14, tzinfo=timezone.utc)      # 1:14 a. m. en Colombia
    dia = datetime(2026, 11, 21, 17, 0, tzinfo=timezone.utc)        # 12:00 m.
    assert sync_odds.odds_budget_left(noche) == 5
    assert sync_odds.odds_budget_left(dia) == 55
