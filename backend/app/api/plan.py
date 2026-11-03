"""Apartado "Plan del día": reparto del presupuesto diario entre los picks del
día (ml/value_betting/bankroll_plan.py) y su seguimiento en el mes."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import Base, engine, get_db
from app.models import PLAN_TABLES, BankPlan, Match, NbaGame, NbaPrediction, Prediction
from ml.value_betting.bankroll_plan import Candidate, build_plan, settle_items

router = APIRouter(prefix="/api/plan", tags=["plan"])

# Deportes del plan. Pedido del usuario (3/11): solo NBA (equipos y jugadores).
# Para volver a incluir el fútbol: ("futbol", "nba").
PLAN_SPORTS = ("nba",)


def ensure_tables() -> None:
    Base.metadata.create_all(engine, tables=PLAN_TABLES)


class PlanDay(BaseModel):
    day: date
    stake: int
    profit: float
    won: int
    lost: int
    pending: int


class PlanResponse(BaseModel):
    day: date
    budget: int
    day_budget: int
    prudent: bool
    frozen: bool                 # ya emitido: no cambia aunque salgan picks nuevos
    items: list[dict]
    total_stake: int
    potential_return: float
    expected_profit: float
    risk: str
    profit: float | None         # del día, cuando hay resultados
    month: dict                  # apostado, ganancia, rendimiento, días
    history: list[PlanDay]


def _bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


def _candidates(db: Session, day: date, zone: ZoneInfo, settings: Settings, now: datetime) -> list[Candidate]:
    from jobs.nba_props import parse_props_market, player_names

    start, end = _bounds(day, zone)
    out: list[Candidate] = []
    for p in [] if "futbol" not in PLAN_SPORTS else db.execute(select(Prediction).join(Match, Match.id == Prediction.match_id).where(
            Prediction.is_pick_of_day.is_(True), Match.kickoff_utc >= max(start, now), Match.kickoff_utc < end,
            Prediction.model_version.in_([settings.model_version, settings.colombia_model_version]))).scalars():
        colombia = p.model_version == settings.colombia_model_version
        out.append(Candidate(
            kind="futbol", ref_id=p.id, event=f"F{p.match_id}", section="Colombia" if colombia else "Europa",
            league=p.match.league.name, home=p.match.home_team.name, away=p.match.away_team.name,
            kickoff=p.match.kickoff_utc.isoformat(), market=p.market, selection=p.selection, player=None,
            bookmaker=p.bookmaker, odds=float(p.bookmaker_odds), probability=float(p.model_probability),
            implied=float(p.implied_probability), ev=float(p.expected_value), validated=not colombia))
    preds = db.execute(select(NbaPrediction).join(NbaGame, NbaGame.id == NbaPrediction.game_id).where(
        NbaPrediction.is_pick_of_day.is_(True), NbaGame.tipoff_utc >= max(start, now), NbaGame.tipoff_utc < end,
        NbaPrediction.model_version.in_([settings.nba_model_version, settings.nba_props_model_version]))).scalars().all()
    names = player_names(db, {pp[0] for p in preds if (pp := parse_props_market(p.market))})
    for p in preds:
        prop = parse_props_market(p.market)
        out.append(Candidate(
            kind="nba", ref_id=p.id, event=f"N{p.game_id}", section="NBA jugadores" if prop else "NBA",
            league="NBA", home=p.game.home_team.name, away=p.game.away_team.name, kickoff=p.game.tipoff_utc.isoformat(),
            market=p.market, selection=p.selection, player=names.get(prop[0]) if prop else None, bookmaker=p.bookmaker,
            odds=float(p.bookmaker_odds), probability=float(p.model_probability),
            implied=float(p.implied_probability), ev=float(p.expected_value), validated=False))
    return [c for c in out if settings.bookmaker_allowed(c.bookmaker) and c.ev > 0]


def _results(db: Session, plans: list[BankPlan]) -> dict[tuple[str, int], bool | None]:
    ids = {"futbol": set(), "nba": set()}
    for plan in plans:
        for i in plan.items:
            ids[i["kind"]].add(i["ref_id"])
    out: dict[tuple[str, int], bool | None] = {}
    if ids["futbol"]:
        for pid, win in db.execute(select(Prediction.id, Prediction.is_win).where(Prediction.id.in_(ids["futbol"]))).all():
            out[("futbol", pid)] = win
    if ids["nba"]:
        for pid, win in db.execute(select(NbaPrediction.id, NbaPrediction.is_win).where(NbaPrediction.id.in_(ids["nba"]))).all():
            out[("nba", pid)] = win
    return out


@router.get("", response_model=PlanResponse)
def plan_of_day(day: date | None = None, tz: str | None = None, db: Session = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    zone = ZoneInfo(tz or settings.local_timezone)
    now = datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    day = day or today
    month_start = day.replace(day=1)
    month_plans = db.execute(select(BankPlan).where(BankPlan.day >= month_start, BankPlan.day <= day)
                             .order_by(BankPlan.day)).scalars().all()
    results = _results(db, month_plans)
    history = []
    for mp in month_plans:
        profit, won, pending = settle_items(mp.items, results)
        history.append(PlanDay(day=mp.day, stake=sum(i["stake"] for i in mp.items), profit=profit, won=won,
                               lost=len(mp.items) - won - pending, pending=pending))
    prev_profit = sum(h.profit for h in history if h.day < day)

    existing = next((mp for mp in month_plans if mp.day == day), None)
    if existing is not None:
        built = build_plan([], existing.budget, 0)   # solo para la forma; los ítems son los congelados
        items = existing.items
        built.update(items=items, day_budget=sum(i["stake"] for i in items) if existing.prudent else existing.budget,
                     prudent=existing.prudent, total_stake=sum(i["stake"] for i in items),
                     potential_return=sum(i["stake"] * i["odds"] for i in items),
                     expected_profit=sum(i["stake"] * i["ev"] for i in items),
                     risk="Bajo" if items and sum(i["stake"] for i in items) <= existing.budget / 2
                     and all(i["validated"] for i in items) else "Moderado")
        frozen = True
    else:
        built = build_plan(_candidates(db, day, zone, settings, now) if day >= today else [],
                           settings.daily_budget_cop, prev_profit)
        frozen = False
        if built["items"] and day == today:   # se emite: desde aquí no cambia
            db.add(BankPlan(day=day, budget=built["budget"], prudent=built["prudent"], items=built["items"],
                            created_at=now))
            db.commit()
            frozen = True
    today_hist = next((h for h in history if h.day == day), None)
    staked = sum(h.stake for h in history)
    settled = sum(i["stake"] for mp in month_plans for i in mp.items
                  if results.get((i["kind"], i["ref_id"])) is not None)
    month_profit = sum(h.profit for h in history)
    return PlanResponse(
        day=day, frozen=frozen, **{k: built[k] for k in ("budget", "day_budget", "prudent", "items", "total_stake",
                                                         "potential_return", "expected_profit", "risk")},
        profit=today_hist.profit if today_hist and today_hist.pending < len(built["items"]) else None,
        month={"profit": month_profit, "staked": staked, "roi": month_profit / settled if settled else None,
               "days": len(history), "stop_loss": -2 * settings.daily_budget_cop},
        history=history,
    )
