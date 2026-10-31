"""Las más probables del día: lo que tiene más probabilidad de darse según las
casas (sin su margen), aunque no pague más de lo justo.

No son picks de valor: la probabilidad de las casas está bien calibrada (en
lo ya jugado, cuando decía 75 % acertaba 75 %), así que aciertan seguido,
pero apostarlas todas deja más o menos el margen de la casa en contra (−5 %
al 30/10). Lo que dijo el modelo NO se usa: cuando coincidía con la casa
acertaba igual o menos. El historial de este filtro se calcula aquí mismo
sobre las evaluaciones liquidadas, para mostrarlo junto a la lista.
"""
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.predictions import _DAY_QUERY, _TZ_QUERY, _day_bounds, _version
from app.core.config import Settings, get_settings
from app.database import get_db
from app.models import MarketEvaluation, Match

router = APIRouter(prefix="/api/likely", tags=["mas-probables"])

MIN_PROB = 0.55   # con cuota 1.50–2.00 la probabilidad justa va de ~50 % a ~65 %
MAX_ITEMS = 12


class LikelyBet(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff_utc: datetime
    market: str
    selection: str
    bookmaker: str
    odds: float
    probability: float          # de las casas, sin su margen
    is_win: bool | None = None


class LikelyRecord(BaseModel):
    n: int
    won: int
    expected: float             # acierto que decían las casas
    roi: float                  # resultado apostando 1 a cada una


class LikelyResponse(BaseModel):
    day: date
    min_probability: float
    min_odds: float
    max_odds: float
    bets: list[LikelyBet]
    record: LikelyRecord | None


def _best_per_match(rows, settings: Settings) -> dict[int, MarketEvaluation]:
    best: dict[int, MarketEvaluation] = {}
    for e in rows:
        if e.market_fair_probability is None or not settings.bookmaker_allowed(e.best_bookmaker):
            continue
        p, o = float(e.market_fair_probability), float(e.best_odds)
        if p < MIN_PROB or not settings.odds_min <= o <= settings.odds_max:
            continue
        if e.match_id not in best or p > float(best[e.match_id].market_fair_probability):
            best[e.match_id] = e
    return best


@router.get("", response_model=LikelyResponse)
def likely(day: date | None = _DAY_QUERY, tz: str | None = _TZ_QUERY,
           scope: Literal["europa", "colombia"] = "europa",
           db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    start, end = _day_bounds(day, tz)
    version = _version(scope, settings)
    rows = db.execute(select(MarketEvaluation).join(Match, Match.id == MarketEvaluation.match_id).where(
        Match.kickoff_utc >= start, Match.kickoff_utc < end, MarketEvaluation.model_version == version)).scalars().all()
    best = sorted(_best_per_match(rows, settings).values(), key=lambda e: -float(e.market_fair_probability))[:MAX_ITEMS]
    bets = [LikelyBet(
        match_id=e.match_id, home_team=e.match.home_team.name, away_team=e.match.away_team.name,
        league=e.match.league.name, kickoff_utc=e.match.kickoff_utc, market=e.market, selection=e.selection,
        bookmaker=e.best_bookmaker or "", odds=float(e.best_odds), probability=float(e.market_fair_probability),
        is_win=e.is_win) for e in best]

    # Historial del mismo filtro (una por partido) en todo lo ya liquidado.
    settled = db.execute(select(MarketEvaluation).where(MarketEvaluation.is_win.isnot(None),
                                                        MarketEvaluation.model_version == version)).scalars().all()
    done = list(_best_per_match(settled, settings).values())
    record = LikelyRecord(
        n=len(done), won=sum(1 for e in done if e.is_win),
        expected=sum(float(e.market_fair_probability) for e in done) / len(done),
        roi=sum((float(e.best_odds) - 1) if e.is_win else -1.0 for e in done) / len(done),
    ) if done else None
    return LikelyResponse(day=start.date() if day is None else day, min_probability=MIN_PROB,
                          min_odds=settings.odds_min, max_odds=settings.odds_max,
                          bets=bets, record=record)
