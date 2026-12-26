"""Apartado "Plan del día" (solo NBA): reparto del presupuesto diario entre las
líneas NBA con ventaja (ml/value_betting/bankroll_plan.py) y su seguimiento
en el mes."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import Settings, get_settings
from app.database import Base, engine, get_db
from app.models import PLAN_TABLES, BankPlan, NbaGame, NbaOdds, NbaPlayerGame, NbaPrediction, NbaPropOdds
from ml.value_betting.bankroll_plan import (
    Candidate, add_lines, as_candidate, day_budget_for, effective, has_repeated_lines, recovery, settle_items, summarize,
)
from ml.value_betting.settlement import bet_won

router = APIRouter(prefix="/api/plan", tags=["plan"])

# Una línea solo se emite con cuotas recientes y cerca del partido: el 4/11 el
# plan de las 8:55 a. m. mostraba a Brunson a 2.00 y desde las 12:23 pagaba 1.57.
FRESH_ODDS = timedelta(hours=2)
EMIT_BEFORE_TIPOFF = timedelta(hours=6)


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
    frozen: bool                 # ya emitido: lo emitido no cambia (solo se agregan líneas nuevas)
    items: list[dict]
    total_stake: int
    potential_return: float
    expected_profit: float
    risk: str
    profit: float | None         # del día, cuando hay resultados
    month: dict                  # apostado, ganancia, rendimiento, días
    draft_items: list[dict]      # con ventaja pero sin emitir: cuotas viejas o partido lejano
    odds_age_hours: float | None # de las cuotas de Betano/Bwin más recientes de hoy
    recovery: dict | None        # cuánto va el mes en contra y en cuántos días se recupera
    yesterday: PlanDay | None
    history: list[PlanDay]


def _bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


def _candidates(db: Session, day: date, zone: ZoneInfo, settings: Settings, now: datetime) -> list[Candidate]:
    """Todas las líneas NBA del día que pasaron la regla de precio (picks y demás
    candidatos), de equipos y de jugadores, en las casas del usuario y sin empezar."""
    from jobs.nba_props import parse_props_market, player_names

    start, end = _bounds(day, zone)
    preds = db.execute(select(NbaPrediction).join(NbaGame, NbaGame.id == NbaPrediction.game_id).where(
        NbaGame.tipoff_utc >= max(start, now), NbaGame.tipoff_utc < end,
        NbaPrediction.model_version.in_([settings.nba_model_version, settings.nba_props_model_version]))).scalars().all()
    names = player_names(db, {pp[0] for p in preds if (pp := parse_props_market(p.market))})
    out = []
    for p in preds:
        if not settings.bookmaker_allowed(p.bookmaker) or float(p.expected_value) <= 0:
            continue
        prop = parse_props_market(p.market)
        out.append(Candidate(
            kind="nba", ref_id=p.id, event=f"N{p.game_id}", group=f"P{prop[0]}" if prop else None,
            section="NBA jugadores" if prop else "NBA", league="NBA", home=p.game.home_team.name,
            away=p.game.away_team.name, kickoff=p.game.tipoff_utc.isoformat(), market=p.market, selection=p.selection,
            player=names.get(prop[0]) if prop else None, bookmaker=p.bookmaker, odds=float(p.bookmaker_odds),
            probability=float(p.model_probability), implied=float(p.implied_probability),
            ev=float(p.expected_value), validated=False))
    return out


def _odds_times(db: Session, game_ids: list[str], settings: Settings) -> dict[str, datetime]:
    """Última foto de cuotas de las casas del usuario, por partido."""
    out: dict[str, datetime] = {}
    if not game_ids:
        return out
    for table in (NbaOdds, NbaPropOdds):
        for gid, book, at in db.execute(select(table.game_id, table.bookmaker, func.max(table.recorded_at))
                                        .where(table.game_id.in_(game_ids)).group_by(table.game_id, table.bookmaker)).all():
            if settings.bookmaker_allowed(book) and (gid not in out or at > out[gid]):
                out[gid] = at
    return out


def _results(db: Session, plans: list[BankPlan]) -> dict[tuple[str, int], bool | str | None]:
    """Resultado de cada línea del plan con el partido mismo: las filas de
    candidatos se rehacen en cada actualización y ref_id deja de existir."""
    from jobs.nba_props import actual_value, parse_props_market

    out: dict[tuple[str, int], bool | str | None] = {}
    for plan in plans:
        for i in plan.items:
            if i["kind"] != "nba":
                continue
            g = db.get(NbaGame, i["event"][1:])
            if g is None or g.status != "FINISHED" or g.home_pts is None:
                continue
            prop = parse_props_market(i["market"])
            if prop is None:
                out[("nba", i["ref_id"])] = bet_won(i["market"], i["selection"], g.home_pts, g.away_pts)
                continue
            if db.execute(select(NbaPlayerGame.game_id).where(NbaPlayerGame.game_id == g.id).limit(1)).first() is None:
                continue   # el registro de jugadores llega después del marcador
            pg = db.get(NbaPlayerGame, (g.id, prop[0]))
            if pg is None or float(pg.minutes or 0) <= 0:
                out[("nba", i["ref_id"])] = "VOID"
                continue
            value = actual_value(pg, prop[1])
            out[("nba", i["ref_id"])] = value > prop[2] if i["selection"] == "OVER" else value < prop[2]
    return out


def _day_record(mp: BankPlan, results) -> PlanDay:
    profit, won, lost, pending = settle_items(mp.items, results)
    return PlanDay(day=mp.day, stake=sum(effective(i)[0] for i in mp.items), profit=profit, won=won, lost=lost, pending=pending)


@router.get("", response_model=PlanResponse)
def plan_of_day(day: date | None = None, tz: str | None = None, db: Session = Depends(get_db),
                settings: Settings = Depends(get_settings)):
    zone = ZoneInfo(tz or settings.local_timezone)
    now = datetime.now(timezone.utc)
    today = now.astimezone(zone).date()
    day = day or today
    if day == today:
        # Dos lecturas a la vez (dos pestañas) no emiten el plan de hoy dos veces:
        # la segunda espera y lee el que dejó la primera.
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('bank_plan'))"))
    month_plans = db.execute(select(BankPlan).where(BankPlan.day >= day.replace(day=1), BankPlan.day <= day)
                             .order_by(BankPlan.day)).scalars().all()
    # Ayer puede ser del mes anterior.
    prev = db.execute(select(BankPlan).where(BankPlan.day == day - timedelta(days=1))).scalar_one_or_none()
    results = _results(db, month_plans + ([prev] if prev else []))
    history = [_day_record(mp, results) for mp in month_plans]
    prev_profit = sum(h.profit for h in history if h.day < day)

    existing = next((mp for mp in month_plans if mp.day == day), None)
    budget = existing.budget if existing else settings.daily_budget_cop
    day_budget, prudent = ((budget // 2 if existing.prudent else budget), existing.prudent) if existing \
        else day_budget_for(budget, prev_profit)
    items = list(existing.items) if existing else []
    if day == today and existing is not None and any(i["kind"] != "nba" for i in items):
        # El plan es solo NBA (3/11): lo de fútbol que haya quedado de la versión
        # anterior se quita del plan de hoy y se rearma con líneas NBA.
        items = [i for i in items if i["kind"] == "nba"]
        existing.items = items
        flag_modified(existing, "items")
        db.commit()
    if (day == today and existing is not None and has_repeated_lines(items)
            and all(datetime.fromisoformat(i["kickoff"]) > now for i in items)):
        # Planes emitidos antes de la regla de una línea por mercado (4/11): si
        # aún no empieza ningún partido, se rearman sin las repetidas.
        items = add_lines([as_candidate(i) for i in items], day_budget)
        existing.items = items
        flag_modified(existing, "items")
        db.commit()
    draft: list[dict] = []
    odds_age = None
    if day == today:
        # Lo emitido no se toca; las líneas que salgan después se agregan si tienen
        # cuotas frescas y el partido está cerca. Las demás quedan como borrador.
        cands = _candidates(db, day, zone, settings, now)
        times = _odds_times(db, [c.event[1:] for c in cands], settings)
        if times:
            odds_age = (now - max(times.values())).total_seconds() / 3600
        ready = [c for c in cands if c.event[1:] in times and now - times[c.event[1:]] <= FRESH_ODDS
                 and datetime.fromisoformat(c.kickoff) - now <= EMIT_BEFORE_TIPOFF]
        new = add_lines(ready, day_budget, items, prudent)
        draft = add_lines(cands, day_budget, items + new, prudent)
        if new:
            items += new
            if existing is None:
                existing = BankPlan(day=day, budget=budget, prudent=prudent, items=items, created_at=now)
                db.add(existing)
            else:
                existing.items = items
                flag_modified(existing, "items")
            db.commit()
            month_plans = [mp for mp in month_plans if mp.day != day] + [existing]
            history = [h for h in history if h.day != day] + [_day_record(existing, results)]
    elif day > today:
        draft = add_lines(_candidates(db, day, zone, settings, now), day_budget, prudent=prudent)   # adelanto, sin guardar
    plan = summarize(items, budget, day_budget, prudent)
    # Cuota de ahora de lo que falta por jugar: la del plan es la de emisión.
    from ml.nba.current_odds import current_prices
    keys = {i["ref_id"]: (i["event"][1:], i["market"], i["selection"], i["bookmaker"]) for i in items
            if i.get("bookmaker") and datetime.fromisoformat(i["kickoff"]) > now}
    prices = current_prices(db, list(keys.values()))

    def _now_price(i: dict) -> dict:
        pr = prices.get(keys.get(i["ref_id"]))
        return {"current_odds": pr.odds, "current_odds_at": pr.at.isoformat(), "line_gone": pr.odds is None} if pr else {}

    plan["items"] = [{**i, "result": {True: "WON", False: "LOST", "VOID": "VOID"}.get(results.get((i["kind"], i["ref_id"]))),
                      **_now_price(i)} for i in items]

    today_hist = next((h for h in history if h.day == day), None)
    staked = sum(h.stake for h in history)
    settled = sum(effective(i)[0] for mp in month_plans for i in mp.items
                  if results.get((i["kind"], i["ref_id"])) not in (None, "VOID"))
    month_profit = sum(h.profit for h in history)
    return PlanResponse(
        day=day, frozen=existing is not None, **plan,
        profit=today_hist.profit if today_hist and today_hist.won + today_hist.lost > 0 else None,
        month={"profit": month_profit, "staked": staked, "roi": month_profit / settled if settled else None,
               "days": len(history), "stop_loss": -2 * settings.daily_budget_cop},
        draft_items=draft, odds_age_hours=odds_age,
        recovery=recovery(prev_profit, plan["expected_profit"]),
        yesterday=_day_record(prev, results) if prev else None,
        history=history,
    )


class RealBet(BaseModel):
    day: date
    ref_id: int
    stake: int      # 0 = no la apostó
    odds: float


@router.post("/real")
def save_real_bet(bet: RealBet, db: Session = Depends(get_db)):
    """Lo que el usuario apostó de verdad en una línea del plan."""
    plan = db.execute(select(BankPlan).where(BankPlan.day == bet.day)).scalar_one_or_none()
    item = next((i for i in plan.items if i["ref_id"] == bet.ref_id), None) if plan else None
    if item is None:
        raise HTTPException(404, "Esa línea no está en el plan.")
    if bet.stake < 0 or (bet.stake > 0 and bet.odds <= 1):
        raise HTTPException(422, "Monto o cuota inválidos.")
    item["real"] = {"stake": bet.stake, "odds": bet.odds}
    flag_modified(plan, "items")
    db.commit()
    return {"ok": True}
