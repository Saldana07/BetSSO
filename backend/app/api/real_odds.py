"""Prueba con cuotas reales y CLV (ver ml/value_betting/real_odds_check.py):
por familia de mercado y para los picks emitidos."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.predictions import _version
from app.core.config import Settings, get_settings
from app.database import get_db
from app.models import Prediction
from ml.value_betting.real_odds_check import MIN_FOR_VALIDATION, MIN_FOR_VERDICT, _mean_t, check, closing_fair

router = APIRouter(prefix="/api/real-odds", tags=["cuotas-reales"])


class PicksClv(BaseModel):
    n: int
    roi: float | None
    roi_t: float | None
    n_same: int                 # con cierre de la misma casa
    clv_same: float | None      # cuota tomada / cierre de esa casa − 1
    n_fair: int                 # con precio justo del cierre (mediana de casas sin margen)
    clv_fair: float | None      # cuota tomada × p justa del cierre − 1
    clv_fair_t: float | None


class RealOddsResponse(BaseModel):
    min_for_verdict: int
    min_for_validation: int
    families: list[dict]
    picks: PicksClv


@router.get("", response_model=RealOddsResponse)
def real_odds(scope: Literal["europa", "colombia"] = "europa", db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings)):
    version = _version(scope, settings)
    families = sorted((f.as_dict() for f in check(db, version, settings).values()), key=lambda f: -f["n"])
    ps = db.execute(select(Prediction).where(Prediction.is_pick_of_day.is_(True), Prediction.settled_at.isnot(None),
                                             Prediction.model_version == version)).scalars().all()
    fc = closing_fair(db, {p.match_id for p in ps})
    roi, roi_t = _mean_t([float(p.profit_loss) for p in ps if p.profit_loss is not None])
    same = [float(p.bookmaker_odds) / float(p.closing_odds) - 1 for p in ps
            if p.closing_odds and p.closing_bookmaker == p.bookmaker]
    fair = [float(p.bookmaker_odds) * fc[(p.match_id, p.market, p.selection)] - 1 for p in ps
            if (p.match_id, p.market, p.selection) in fc]
    clv_same, _ = _mean_t(same)
    clv_fair, clv_fair_t = _mean_t(fair)
    return RealOddsResponse(
        min_for_verdict=MIN_FOR_VERDICT, min_for_validation=MIN_FOR_VALIDATION, families=families,
        picks=PicksClv(n=len(ps), roi=roi, roi_t=roi_t, n_same=len(same), clv_same=clv_same, n_fair=len(fair),
                       clv_fair=clv_fair, clv_fair_t=clv_fair_t))
