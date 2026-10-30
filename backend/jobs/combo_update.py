"""Combinada recomendada del día: modelo de forma reciente, apartado aparte.

    python -m jobs.combo_update            # liquida lo terminado y arma hoy + el adelanto de mañana
    python -m jobs.combo_update --settle   # solo liquida

No gasta consultas: usa los partidos, cuotas y registros ya guardados. No lee
nada de los otros modelos (predicciones, evaluaciones, pesos): solo resultados
crudos, cuotas de Betano/Bwin y el parte de lesiones de la NBA.

La de hoy queda EMITIDA en cuanto se arma (cuenta en el contador y no se
rehace); la de mañana es un adelanto que se rehace en cada actualización.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from math import prod
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import Base, SessionLocal, engine
from app.models import COMBO_TABLES, ComboLeg, ComboPick, Match, NbaGame, NbaPlayerGame, Odds
from ml.form.combo import Combo, Leg, best_combo, candidate_legs
from ml.form.football import FormParams, FormRatings
from ml.value_betting.settlement import bet_won

MODEL_VERSION = "forma-v1"
settings = get_settings()


def ensure_tables() -> None:
    """Crea las tablas de la combinada si no existen (no toca las demás)."""
    Base.metadata.create_all(engine, tables=COMBO_TABLES)


def _params(path, cls, keys):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))["params"]
        return cls(**{k: data[k] for k in keys if k in data})
    except (OSError, KeyError, ValueError, TypeError):
        return cls()


def day_bounds(day: date) -> tuple[datetime, datetime]:
    zone = ZoneInfo(settings.local_timezone)
    start = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


# --- Fútbol ---------------------------------------------------------------------

def football_ratings(db: Session, now: datetime) -> FormRatings:
    from ml.form.backtest import OUT
    ratings = FormRatings(_params(OUT, FormParams, ("slow", "fast", "mix", "league_rate")))
    rows = db.execute(select(Match.league_id, Match.home_team_id, Match.away_team_id, Match.home_goals,
                             Match.away_goals, Match.kickoff_utc)
                      .where(Match.home_goals.isnot(None), Match.away_goals.isnot(None), Match.kickoff_utc < now)
                      .order_by(Match.kickoff_utc)).all()
    for league, home, away, hg, ag, when in rows:
        ratings.update(league, home, away, hg, ag, when)
    return ratings


def latest_odds(db: Session, match_ids: list[int]) -> dict:
    """{partido: {casa: {(mercado, selección): cuota}}}: la última foto de las casas del usuario."""
    out: dict = defaultdict(lambda: defaultdict(dict))
    rows = db.execute(select(Odds).where(Odds.match_id.in_(match_ids), Odds.snapshot_type == "LIVE")
                      .order_by(Odds.recorded_at)).scalars().all()
    for o in rows:
        if settings.bookmaker_allowed(o.bookmaker):
            out[o.match_id][o.bookmaker][(o.market, o.selection)] = float(o.odds_value)
    return out


def football_legs(db: Session, start: datetime, end: datetime, ratings: FormRatings) -> list[Leg]:
    matches = db.execute(select(Match).where(Match.kickoff_utc >= start, Match.kickoff_utc < end,
                                             Match.status == "SCHEDULED")).scalars().all()
    matches = [m for m in matches if ratings.known(m.home_team_id) and ratings.known(m.away_team_id)]
    odds = latest_odds(db, [m.id for m in matches])
    legs = []
    for m in matches:
        if m.id not in odds:
            continue
        probs = ratings.market_probabilities(m.league_id, m.home_team_id, m.away_team_id)
        lam_h, lam_a = ratings.expected_goals(m.league_id, m.home_team_id, m.away_team_id)
        info = {
            "sport": "FUTBOL", "match_id": m.id, "home": m.home_team.name, "away": m.away_team.name,
            "league": m.league.name, "kickoff": m.kickoff_utc,
            "form": {"expected_goals": [round(lam_h, 2), round(lam_a, 2)],
                     "home": ratings.form_note(m.home_team_id), "away": ratings.form_note(m.away_team_id)},
        }
        for book, prices in odds[m.id].items():
            for (market, sel), o in prices.items():
                p = probs.get(f"{market}_{sel}")
                if p is not None:
                    legs.append(Leg(("F", m.id), market, sel, book, o, p, info))
    return legs


# --- NBA (líneas de jugadores) ----------------------------------------------------

def nba_legs(db: Session, start: datetime, end: datetime) -> list[Leg]:
    from jobs.nba_props import injury_flags, latest_lines, player_names, props_market
    from ml.form.nba_players import OUT, PlayerFormParams, add_form
    from ml.nba.player_sources import ALL_STATS
    from ml.nba.props import load_player_frame, prob

    games = db.execute(select(NbaGame).where(NbaGame.tipoff_utc >= start, NbaGame.tipoff_utc < end,
                                             NbaGame.status == "SCHEDULED")).scalars().all()
    if not games:
        return []
    lines = latest_lines(db, [g.id for g in games])
    if not lines:
        return []
    try:
        saved = json.loads(OUT.read_text(encoding="utf-8"))
        alphas = saved["alphas"]
    except (OSError, KeyError, ValueError):
        return []   # sin la validación no hay dispersión medida: no se inventa
    params = _params(OUT, PlayerFormParams, ("hl_fast", "hl_slow", "mix", "min_games"))
    frame = add_form(load_player_frame(db), params, shift=False)
    state = frame.groupby("player_id", sort=False).tail(1).set_index("player_id")
    last5 = {s: frame.groupby("player_id", sort=False)[s.lower()].apply(lambda x: [float(v) for v in x.tail(5)])
             for s in ALL_STATS}
    out_ids, doubt_ids = injury_flags(db, games)
    legs = []
    for g in games:
        for (pid, stat, line), books in lines.get(g.id, {}).items():
            if pid in out_ids or pid in doubt_ids or pid not in state.index:
                continue
            st = state.loc[pid]
            mu = st.get(f"mu_{stat.lower()}")
            # Sin partidos recientes (lesión larga, fuera de rotación) la racha no dice nada.
            if mu is None or not mu == mu or (g.game_date - st["game_date"]).days > 10:
                continue
            recent = last5[stat].get(pid, [])
            info = {
                "sport": "NBA", "nba_game_id": g.id, "player_id": pid, "home": g.home_team.name,
                "away": g.away_team.name, "league": "NBA", "kickoff": g.tipoff_utc,
                "form": {"projection": round(float(mu), 1), "line": line, "last5": recent,
                         "over_last5": sum(v > line for v in recent)},
            }
            for book, sides in books.items():
                if not settings.bookmaker_allowed(book):
                    continue
                for side, o in sides.items():
                    p = prob(float(mu), line, side, alphas.get(stat, 0.0))
                    if p == p:
                        legs.append(Leg(("N", g.id), props_market(pid, stat, line), side, book, o, p, info))
    resolved = player_names(db, {l.info["player_id"] for l in legs})
    for l in legs:
        l.info["player_name"] = resolved.get(l.info["player_id"])
    return legs


# --- Armar y guardar ---------------------------------------------------------------

def _store(db: Session, day: date, combo: Combo, issued: bool, now: datetime) -> ComboPick:
    pick = ComboPick(day=day, model_version=MODEL_VERSION, bookmaker=combo.bookmaker, combined_odds=combo.odds,
                     probability=combo.prob, expected_value=combo.ev, issued=issued, generated_at=now)
    for i, leg in enumerate(combo.legs):
        info = leg.info
        pick.legs.append(ComboLeg(
            position=i, sport=info["sport"], match_id=info.get("match_id"), nba_game_id=info.get("nba_game_id"),
            player_id=info.get("player_id"), player_name=info.get("player_name"), home_team=info["home"],
            away_team=info["away"], league=info["league"], kickoff_utc=info["kickoff"], market=leg.market,
            selection=leg.selection, odds=leg.odds, probability=leg.prob, form=info["form"]))
    db.add(pick)
    return pick


def build(db: Session, now: datetime) -> str:
    today = now.astimezone(ZoneInfo(settings.local_timezone)).date()
    db.execute(delete(ComboPick).where(ComboPick.day < today, ComboPick.issued.is_(False),
                                       ComboPick.model_version == MODEL_VERSION))
    ratings = None
    notes = []
    for day in (today, today + timedelta(days=1)):
        existing = db.execute(select(ComboPick).where(ComboPick.day == day, ComboPick.model_version == MODEL_VERSION)
                              ).scalar_one_or_none()
        if existing is not None and existing.issued:
            notes.append(f"{day}: ya emitida, se mantiene")
            continue
        if existing is not None:
            db.delete(existing)
            db.flush()
        start, end = day_bounds(day)
        start = max(start, now)
        if ratings is None:
            ratings = football_ratings(db, now)
        legs = football_legs(db, start, end, ratings) + nba_legs(db, start, end)
        combo = best_combo(legs)
        n_ok = len(candidate_legs(legs))
        if combo is None:
            notes.append(f"{day}: sin combinada ({len(legs)} selecciones vistas, {n_ok} cumplen)")
            continue
        _store(db, day, combo, issued=day == today, now=now)
        notes.append(f"{day}: {len(combo.legs)} selecciones en {combo.bookmaker}, cuota {combo.odds:.2f}, "
                     f"prob {combo.prob:.0%}, ventaja {combo.ev:+.1%} ({n_ok} candidatas)")
    db.commit()
    return "; ".join(notes)


# --- Liquidar ------------------------------------------------------------------------

def leg_result(db: Session, leg: ComboLeg) -> str | None:
    if leg.sport == "FUTBOL":
        m = db.get(Match, leg.match_id) if leg.match_id else None
        if m is None or m.status == "POSTPONED":
            return "VOID" if m is None or m.kickoff_utc < datetime.now(timezone.utc) - timedelta(days=2) else None
        if m.status != "FINISHED" or m.home_goals is None or m.away_goals is None:
            return None
        return "WON" if bet_won(leg.market, leg.selection, m.home_goals, m.away_goals) else "LOST"
    from jobs.nba_props import actual_value, parse_props_market
    g = db.get(NbaGame, leg.nba_game_id) if leg.nba_game_id else None
    if g is None or g.status != "FINISHED":
        return None
    rows = db.execute(select(NbaPlayerGame).where(NbaPlayerGame.game_id == g.id)).scalars().all()
    if not rows:
        return None   # el registro de jugadores llega después del resultado
    parsed = parse_props_market(leg.market)
    row = next((r for r in rows if r.player_id == leg.player_id), None)
    if parsed is None or row is None:
        return "VOID"   # no jugó: la casa anula esa selección
    _, stat, line = parsed
    value = actual_value(row, stat)
    return "WON" if (value > line) == (leg.selection == "OVER") else "LOST"


def combo_outcome(legs: list[tuple[str | None, float]]) -> tuple[str | None, float | None]:
    """(resultado, ganancia en unidades) según (resultado, cuota) de cada
    selección: una perdida pierde la combinada aunque falten otras; las
    anuladas se quitan y la cuota queda con las demás (regla de las casas)."""
    results = [r for r, _ in legs]
    if "LOST" in results:
        return "LOST", -1.0
    if None in results:
        return None, None
    won = [o for r, o in legs if r == "WON"]
    return ("WON", prod(won) - 1) if won else ("VOID", 0.0)


def settle(db: Session, now: datetime) -> str:
    pending = db.execute(select(ComboPick).where(ComboPick.settled_at.is_(None), ComboPick.issued.is_(True),
                                                 ComboPick.model_version == MODEL_VERSION)).scalars().all()
    done = 0
    for c in pending:
        for leg in c.legs:
            if leg.result is None:
                leg.result = leg_result(db, leg)
        c.result, c.profit_loss = combo_outcome([(l.result, float(l.odds)) for l in c.legs])
        if c.result is not None:
            c.settled_at = now
            done += 1
    db.commit()
    return f"{done} combinadas liquidadas, {len(pending) - done} pendientes"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settle", action="store_true", help="solo liquidar")
    args = ap.parse_args()
    ensure_tables()
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        print(settle(db, now))
        if not args.settle:
            print(build(db, now))
    finally:
        db.close()


if __name__ == "__main__":
    main()
