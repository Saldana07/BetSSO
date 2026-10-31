"""Cuotas por liga: una consulta por liga y día, y vuelta a partido por partido si el plan la rechaza."""
from datetime import datetime, timezone
from types import SimpleNamespace as NS

from ml.ingestion import sync_odds
from ml.ingestion.api_football_client import APIFootballError


def match(i, league, api_id):
    return NS(id=i, api_match_id=api_id, season="2026", league=NS(api_league_id=league))


class FakeDb:
    def commit(self):
        pass


class FakeClient:
    def __init__(self, refuse=False):
        self.calls, self.refuse = [], refuse

    def get_odds_page(self, league, season, date, page):
        self.calls.append((league, season, page))
        if self.refuse:
            raise APIFootballError("API-Football devolvió errores en /odds: {'plan': 'Free plans do not have access'}")
        return [{"fixture": {"id": f}} for f in {39: [101, 102, 103], 140: [201, 202]}[league]], 1


def test_una_consulta_por_liga(monkeypatch):
    monkeypatch.setattr(sync_odds, "upsert_odds_for_match", lambda *a: 5)
    ms = [match(1, 39, 101), match(2, 39, 102), match(3, 140, 201), match(4, 140, 202), match(5, 61, 301)]
    client = FakeClient()
    covered, spent, inserted = sync_odds.fetch_by_league(FakeDb(), client, ms, "2026-10-31", "LIVE",
                                                         datetime.now(timezone.utc), budget=30)
    assert covered == {1, 2, 3, 4} and spent == 2 and inserted == 20   # la liga 61 tiene 1 partido: va por partido
    assert client.calls == [(39, 2026, 1), (140, 2026, 1)]


def test_si_el_plan_rechaza_se_sigue_por_partido(monkeypatch):
    monkeypatch.setattr(sync_odds, "upsert_odds_for_match", lambda *a: 5)
    ms = [match(1, 39, 101), match(2, 39, 102), match(3, 140, 201), match(4, 140, 202)]
    client = FakeClient(refuse=True)
    covered, spent, _ = sync_odds.fetch_by_league(FakeDb(), client, ms, "2026-10-31", "LIVE",
                                                  datetime.now(timezone.utc), budget=30)
    assert covered == set() and spent == 1 and len(client.calls) == 1   # una sola consulta perdida


def test_respeta_el_tope(monkeypatch):
    monkeypatch.setattr(sync_odds, "upsert_odds_for_match", lambda *a: 5)
    ms = [match(1, 39, 101), match(2, 39, 102), match(3, 140, 201), match(4, 140, 202)]
    covered, spent, _ = sync_odds.fetch_by_league(FakeDb(), FakeClient(), ms, "2026-10-31", "LIVE",
                                                  datetime.now(timezone.utc), budget=1)
    assert spent == 1 and covered == {1, 2}
