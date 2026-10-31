"""Contador de las líneas que muestran las tarjetas: la más probable según el
modelo y la más probable según el mercado (casas sin margen), en las casas del
usuario y con cuota de los picks. Usa las evaluaciones ya liquidadas (fútbol y
NBA las liquidan en cada verificación), con la misma regla que las tarjetas."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import get_db
from app.models import MarketEvaluation, NbaEvaluation

router = APIRouter(prefix="/api/model-lines", tags=["lineas"])

MIN_MARKET_PROB = 0.45   # igual que likely_frontier: la del mercado necesita al menos esto


class LineRecord(BaseModel):
    n: int
    won: int
    expected: float | None      # probabilidad media que daba (modelo o mercado)
    roi: float | None           # apostando 1 a cada una con su cuota


class ModelLinesResponse(BaseModel):
    model: LineRecord
    market: LineRecord


def _record(rows: list[tuple[float, float, bool]]) -> LineRecord:
    """rows = (probabilidad que daba, cuota, ¿se dio?)"""
    n = len(rows)
    if not n:
        return LineRecord(n=0, won=0, expected=None, roi=None)
    return LineRecord(n=n, won=sum(1 for *_, w in rows if w), expected=sum(p for p, *_ in rows) / n,
                      roi=sum((o - 1) if w else -1.0 for _, o, w in rows) / n)


@router.get("", response_model=ModelLinesResponse)
def model_lines(scope: Literal["europa", "colombia", "nba", "nba_players"] = "europa",
                db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if scope in ("nba", "nba_players"):
        from app.api.nba import _version as nba_version
        version = nba_version("player" if scope == "nba_players" else "team", settings)
        table, key = NbaEvaluation, NbaEvaluation.game_id
    else:
        from app.api.predictions import _version
        version = _version(scope, settings)
        table, key = MarketEvaluation, MarketEvaluation.match_id
    rows = db.execute(select(table).where(table.model_version == version, table.is_win.isnot(None))).scalars().all()
    by_event: dict = {}
    for e in rows:
        if settings.bookmaker_allowed(e.best_bookmaker) and settings.odds_min <= float(e.best_odds) <= settings.odds_max:
            by_event.setdefault(getattr(e, key.key), []).append(e)
    model_rows, market_rows = [], []
    for es in by_event.values():
        m = max(es, key=lambda e: (float(e.model_probability), float(e.best_odds)))
        model_rows.append((float(m.model_probability), float(m.best_odds), bool(m.is_win)))
        fair = [e for e in es if e.market_fair_probability is not None and float(e.market_fair_probability) >= MIN_MARKET_PROB]
        if fair:
            k = max(fair, key=lambda e: (float(e.market_fair_probability), float(e.best_odds)))
            market_rows.append((float(k.market_fair_probability), float(k.best_odds), bool(k.is_win)))
    return ModelLinesResponse(model=_record(model_rows), market=_record(market_rows))
