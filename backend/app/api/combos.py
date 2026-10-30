"""Apartado "Combinada recomendada": la combinada del modelo de forma reciente
(jobs/combo_update.py), su contador propio y lo que dijo la prueba con el
historial (ml/form/backtest.py y ml/form/nba_players.py)."""
import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.predictions import _DAY_QUERY, _TZ_QUERY
from app.database import get_db
from app.models import ComboPick
from app.schemas import ComboDayResponse, ComboLegOut, ComboOut, ComboPerformance, ComboRecord
from jobs.combo_update import MODEL_VERSION
from ml.form.backtest import OUT as FOOTBALL_VALIDATION
from ml.form.nba_players import OUT as NBA_VALIDATION

router = APIRouter(prefix="/api/combos", tags=["combinada"])


def _read(path, keys) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {k: data.get(k) for k in keys}


def _combo_out(c: ComboPick) -> ComboOut:
    return ComboOut(
        day=c.day, bookmaker=c.bookmaker, combined_odds=float(c.combined_odds), probability=float(c.probability),
        expected_value=float(c.expected_value), issued=c.issued, result=c.result,
        profit_loss=float(c.profit_loss) if c.profit_loss is not None else None,
        legs=[ComboLegOut(sport=l.sport, home_team=l.home_team, away_team=l.away_team, league=l.league,
                          kickoff_utc=l.kickoff_utc, player_name=l.player_name, market=l.market, selection=l.selection,
                          odds=float(l.odds), probability=float(l.probability), result=l.result, form=l.form)
              for l in c.legs],
    )


def performance(db: Session) -> ComboPerformance:
    issued = db.execute(select(ComboPick).where(ComboPick.issued.is_(True), ComboPick.model_version == MODEL_VERSION)
                        .order_by(ComboPick.day.desc())).scalars().all()
    settled = [c for c in issued if c.result is not None]
    staked = [c for c in settled if c.result != "VOID"]
    profit = sum(float(c.profit_loss or 0) for c in settled)
    return ComboPerformance(
        issued=len(issued), settled=len(settled), won=sum(c.result == "WON" for c in settled),
        lost=sum(c.result == "LOST" for c in settled), void=sum(c.result == "VOID" for c in settled),
        profit=profit, roi=profit / len(staked) if staked else None,
        recent=[ComboRecord(day=c.day, combined_odds=float(c.combined_odds), n_legs=len(c.legs), result=c.result,
                            profit_loss=float(c.profit_loss) if c.profit_loss is not None else None)
                for c in issued[:10]],
    )


@router.get("", response_model=ComboDayResponse)
def combo_of_day(day: date | None = _DAY_QUERY, tz: str | None = _TZ_QUERY, db: Session = Depends(get_db)):
    if day is None:
        try:
            zone = ZoneInfo(tz) if tz else timezone.utc
        except (ZoneInfoNotFoundError, ValueError):
            zone = timezone.utc
        day = datetime.now(zone).date()
    combo = db.execute(select(ComboPick).where(ComboPick.day == day, ComboPick.model_version == MODEL_VERSION)
                       ).scalar_one_or_none()
    return ComboDayResponse(
        day=day,
        combo=_combo_out(combo) if combo else None,
        performance=performance(db),
        validation={
            "football": _read(FOOTBALL_VALIDATION, ("params", "test_from", "test_to", "n_test_matches", "quality",
                                                    "by_mix", "average_odds", "best_odds")),
            "nba": _read(NBA_VALIDATION, ("params", "closing_test", "by_mix")),
        },
    )
