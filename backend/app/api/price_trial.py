"""Europa por precio, a prueba: picks del día, contador propio y lo que solo se sigue.
Ver ml/value_betting/price_lines.py."""
from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.predictions import _DAY_QUERY, _TZ_QUERY, _day_bounds
from app.core.config import Settings, get_settings
from app.database import get_db
from app.models import Match, Prediction
from ml.value_betting.extra_lines import EXTRA_FAMILIES
from ml.value_betting.price_lines import TRIAL_FAMILIES, TRIAL_MAX_STAKE, closing_prices, price_check, summarize
from ml.value_betting.real_odds_check import MIN_FOR_VALIDATION, family

router = APIRouter(prefix="/api/price-trial", tags=["a-prueba"])


class TrialLine(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    league: str
    kickoff_utc: datetime
    market: str
    selection: str
    bookmaker: str
    odds: float
    probability: float           # justa según las demás casas
    expected_value: float
    min_odds: float              # vale desde
    stake: float                 # fracción de la banca
    is_win: bool | None = None


class TrialCounter(BaseModel):
    n: int                       # emitidas y jugadas
    won: int
    roi: float | None
    n_clv: int
    clv: float | None


class MixedCounter(BaseModel):
    label: str
    n: int
    won: int
    roi: float | None


class ExtraLine(TrialLine):
    group: str                   # Goles | Córners | Faltas


class TrialResponse(BaseModel):
    extra_lines: list[ExtraLine]  # goles, córners y faltas a prueba (sin ventaja comprobada)
    extra: list[MixedCounter]
    mixed: list[MixedCounter]    # picks muy probables (modelo + casa), por rango de cuota
    goal: int
    max_stake: float
    status: str                  # A_PRUEBA | DETENIDA (va mal) | COMPLETA
    measured: int                # tarjetas por precio ya jugadas (emitidas o no): lo que cuenta para la meta
    lines: list[TrialLine]
    following_today: int         # otras con ventaja de precio: se miden, no se apuestan
    followed_settled: int
    counter: TrialCounter


@router.get("", response_model=TrialResponse)
def price_trial(day: date | None = _DAY_QUERY, tz: str | None = _TZ_QUERY, db: Session = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    start, end = _day_bounds(day, tz)
    version = settings.price_model_version
    today = db.execute(select(Prediction).join(Match, Prediction.match_id == Match.id).where(
        Prediction.model_version == version, Match.kickoff_utc >= start, Match.kickoff_utc < end)
        .order_by(Match.kickoff_utc)).scalars().all()
    lines = [TrialLine(
        match_id=p.match_id, home_team=p.match.home_team.name, away_team=p.match.away_team.name,
        league=p.match.league.name, kickoff_utc=p.match.kickoff_utc, market=p.market, selection=p.selection,
        bookmaker=p.bookmaker or "", odds=float(p.bookmaker_odds), probability=float(p.model_probability),
        expected_value=float(p.expected_value),
        min_odds=round((1 + settings.min_pick_ev) / float(p.model_probability), 2),
        stake=float(p.kelly_fraction or 0), is_win=p.is_win) for p in today if p.is_pick_of_day]

    issued = list(db.execute(select(Prediction).where(
        Prediction.model_version == version, Prediction.is_pick_of_day.is_(True),
        Prediction.is_win.isnot(None))).scalars())
    c = summarize("issued", issued, closing_prices(db, issued))
    checks = price_check(db, settings, fresh=True)
    trial = [checks[f] for f in TRIAL_FAMILIES if f in checks]
    status = ("COMPLETA" if any(t.n >= MIN_FOR_VALIDATION for t in trial)
              else "DETENIDA" if any(t.verdict == "EN_CONTRA" for t in trial) else "A_PRUEBA")
    played = list(db.execute(select(Prediction).where(
        Prediction.model_version == settings.mixed_model_version, Prediction.is_pick_of_day.is_(True),
        Prediction.is_win.isnot(None))).scalars())
    mixed = []
    for label, ps in ((f"{settings.odds_min:.2f}–{settings.odds_max:.2f}", [p for p in played if float(p.bookmaker_odds) >= settings.odds_min]),
                      ("menor a 1.50 (24/11, por error)", [p for p in played if float(p.bookmaker_odds) < settings.odds_min])):
        if ps or not mixed:
            k = summarize(label, ps, {})
            mixed.append(MixedCounter(label=label, n=k.n, won=k.won, roi=k.roi))
    extra_today = db.execute(select(Prediction).join(Match, Prediction.match_id == Match.id).where(
        Prediction.model_version == settings.extra_model_version, Prediction.is_pick_of_day.is_(True),
        Match.kickoff_utc >= start, Match.kickoff_utc < end).order_by(Match.kickoff_utc)).scalars().all()
    extra_lines = [ExtraLine(
        group=EXTRA_FAMILIES[family(p.market)], match_id=p.match_id, home_team=p.match.home_team.name,
        away_team=p.match.away_team.name, league=p.match.league.name, kickoff_utc=p.match.kickoff_utc,
        market=p.market, selection=p.selection, bookmaker=p.bookmaker or "", odds=float(p.bookmaker_odds),
        probability=float(p.model_probability), expected_value=float(p.expected_value), min_odds=0,
        stake=float(p.kelly_fraction or 0), is_win=p.is_win) for p in extra_today]
    extra_played = list(db.execute(select(Prediction).where(
        Prediction.model_version == settings.extra_model_version, Prediction.is_pick_of_day.is_(True),
        Prediction.is_win.isnot(None))).scalars())
    extra = []
    for fam, label in EXTRA_FAMILIES.items():
        k = summarize(label, [p for p in extra_played if family(p.market) == fam], {})
        extra.append(MixedCounter(label=label, n=k.n, won=k.won, roi=k.roi))
    return TrialResponse(
        extra_lines=extra_lines, extra=extra,
        mixed=mixed,
        goal=MIN_FOR_VALIDATION, max_stake=TRIAL_MAX_STAKE, status=status, measured=sum(t.n for t in trial),
        lines=lines, following_today=sum(1 for p in today if not p.is_pick_of_day),
        followed_settled=sum(k.n for f, k in checks.items() if f not in TRIAL_FAMILIES),
        counter=TrialCounter(n=c.n, won=c.won, roi=c.roi, n_clv=c.n_clv, clv=c.clv))
