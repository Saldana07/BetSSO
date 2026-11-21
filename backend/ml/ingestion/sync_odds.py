"""Sincroniza cuotas para los partidos de una fecha ya presentes en la DB
(ejecutar sync_fixtures.py primero). Cada corrida inserta un nuevo snapshot
de cuotas (no sobreescribe) para poder reconstruir la evolución apertura ->
cierre requerida por la metodología de value betting.

Uso:
    python -m ml.ingestion.sync_odds --date 2026-09-14 --snapshot-type OPENING
    python -m ml.ingestion.sync_odds --date 2026-09-14 --snapshot-type LIVE --fresh-hours 3
"""
import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, union_all
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import SessionLocal
from app.models import Match, Odds
from ml.ingestion.api_football_client import APIFootballClient, APIFootballError
from ml.ingestion.mappers import upsert_odds_for_match

settings = get_settings()


def team_history_counts(db: Session, team_ids: set[int]) -> dict[int, int]:
    """Partidos jugados (con resultado) de cada equipo, en una sola consulta."""
    if not team_ids:
        return {}
    played = (Match.status == "FINISHED") & Match.home_goals.isnot(None)
    sides = union_all(
        select(Match.home_team_id.label("team_id")).where(played, Match.home_team_id.in_(team_ids)),
        select(Match.away_team_id.label("team_id")).where(played, Match.away_team_id.in_(team_ids)),
    ).subquery()
    counts = dict(db.execute(select(sides.c.team_id, func.count()).group_by(sides.c.team_id)).all())
    return {t: counts.get(t, 0) for t in team_ids}


def last_odds_at(db: Session, match_id: int, snapshot_type: str = "LIVE") -> datetime | None:
    return db.execute(select(func.max(Odds.recorded_at)).where(
        Odds.match_id == match_id, Odds.snapshot_type == snapshot_type)).scalar_one_or_none()


COUNT_MARKETS = ("SOT_OU%", "FOULS_OU%", "SHOTS_OU%", "CARDS_OU%")


def leagues_with_count_markets(db: Session, days: int = 60) -> set[int]:
    """Ligas donde las casas del usuario ofrecieron tiros/faltas/tarjetas en al
    menos la mitad de los partidos consultados: de ahí salen los picks de
    Europa (en goles y 1X2 el modelo no le gana a la casa)."""
    from sqlalchemy import or_
    since = datetime.now(timezone.utc) - timedelta(days=days)
    queried: dict[int, set[int]] = {}
    for lg, mid in db.execute(select(Match.league_id, Odds.match_id).join(Match, Match.id == Odds.match_id)
                              .where(Odds.snapshot_type == "LIVE", Odds.recorded_at > since).distinct()).all():
        queried.setdefault(lg, set()).add(mid)
    allowed = sorted(settings.allowed_bookmaker_set | settings.reference_bookmaker_set) if settings.allowed_bookmaker_set else []
    counted: dict[int, set[int]] = {}
    q = (select(Match.league_id, Odds.match_id).join(Match, Match.id == Odds.match_id)
         .where(Odds.snapshot_type == "LIVE", Odds.recorded_at > since, or_(*[Odds.market.like(p) for p in COUNT_MARKETS])))
    if allowed:
        q = q.where(func.lower(Odds.bookmaker).in_(allowed))
    for lg, mid in db.execute(q.distinct()).all():
        counted.setdefault(lg, set()).add(mid)
    return {lg for lg, ms in queried.items() if len(ms) >= 3 and len(counted.get(lg, ())) / len(ms) >= 0.5}


def prioritize(db: Session, matches: list[Match]) -> list[Match]:
    """Orden para gastar el tope: Colombia (todo puede dar pick), ligas con
    mercados de conteo en las casas del usuario, y el resto (solo análisis)."""
    from ml.features.colombia import is_colombian
    rich = leagues_with_count_markets(db)
    return sorted(matches, key=lambda m: (0 if is_colombian(m) else 1 if m.league_id in rich else 2, m.kickoff_utc))


def odds_budget_left(now: datetime | None = None) -> int:
    """Lo que queda del tope de cuotas. De noche (de la renovación a las 6:00
    hora local) solo hasta odds_night_budget: el resto es para la mañana,
    cuando las cuotas sirven para los partidos del día."""
    from zoneinfo import ZoneInfo

    from ml.ingestion import api_usage
    spent = api_usage.breakdown().get("cuotas", 0)
    cap = settings.odds_daily_budget
    hour = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(settings.local_timezone)).hour
    if hour < 6 or hour >= 19:
        cap = min(cap, settings.odds_night_budget)
    return max(0, min(cap - spent, api_usage.DAILY_LIMIT - api_usage.used_today()))


# Cuotas por liga (una consulta por liga y día en vez de una por partido).
# APAGADO: probado el 1/11 contra la API, el plan gratis exige `season` y solo
# deja 2022-2024 ("Free plans do not have access to this season"). Pedir el día
# entero sin liga sí funciona pero son 63 páginas mezcladas (~630 partidos):
# más que el tope diario. Con un plan pago basta ponerlo en True.
LEAGUE_MODE = False
_PLAN_REFUSAL = ("plan", "access", "season", "subscription")


def fetch_by_league(db: Session, client, matches: list[Match], date: str, snapshot_type: str,
                    recorded_at: datetime, budget: int) -> tuple[set[int], int, int]:
    """(partidos cubiertos, consultas gastadas, filas insertadas). Recorre las
    ligas en el orden de prioridad de `matches`; solo ligas con 2+ partidos
    pendientes (con uno, por partido cuesta lo mismo)."""
    by_api = {m.api_match_id: m for m in matches if m.api_match_id}
    groups: dict[tuple[int, int], list[Match]] = {}
    for m in matches:
        if m.league and m.league.api_league_id and m.api_match_id and m.season and m.season[:4].isdigit():
            groups.setdefault((m.league.api_league_id, int(m.season[:4])), []).append(m)
    covered: set[int] = set()
    spent = inserted = 0
    for (league, season), ms in groups.items():
        if len([m for m in ms if m.id not in covered]) < 2:
            continue
        page, total = 1, 1
        while page <= total and spent < budget:
            try:
                items, total = client.get_odds_page(league, season, date, page)
            except APIFootballError as exc:
                spent += 1
                text = str(exc).lower()
                if any(w in text for w in _PLAN_REFUSAL):
                    print(f"  [!] El plan no deja pedir cuotas por liga ({exc}): se sigue partido por partido.")
                    return covered, spent, inserted
                print(f"  [!] cuotas de la liga {league}: {exc}")
                if "limit" in text:
                    return covered, spent, inserted
                break
            spent += 1
            for item in items:
                m = by_api.get((item.get("fixture") or {}).get("id"))
                if m is not None:
                    inserted += upsert_odds_for_match(db, m.id, item, snapshot_type, recorded_at)
                    covered.add(m.id)
            db.commit()
            page += 1
        if spent >= budget:
            break
    if groups:
        print(f"Por liga: {len(covered)} partidos con {spent} consultas.")
    return covered, spent, inserted


def sync_odds(date: str, snapshot_type: str, only_with_history: bool = True, limit: int | None = None,
              fresh_hours: float | None = None, budget: bool = True) -> int:
    """`fresh_hours`: no vuelve a pedir las cuotas de un partido si las que hay
    tienen menos de esas horas (actualizar dos veces no gasta el doble)."""
    day_start = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)
    now = datetime.now(timezone.utc)

    db = SessionLocal()
    total_inserted = 0
    try:
        # Solo partidos aún no jugados necesitan cuotas — pedirlas para
        # partidos FINISHED/LIVE desperdicia cuota diaria de API-Football
        # (100 req/día en el plan Free) sin ningún uso para el pick del día.
        matches = db.execute(
            select(Match).where(
                Match.kickoff_utc >= max(day_start, now),
                Match.kickoff_utc < day_end,
                Match.status == "SCHEDULED",
            )
        ).scalars().all()

        if not matches:
            print(f"No hay partidos SCHEDULED en DB para {date}. Ejecuta sync_fixtures.py primero.")
            return 0

        if only_with_history:
            # Solo pedimos cuotas de partidos que podrían generar un pick.
            # generate_daily_pick descarta los equipos sin historial, así que
            # pedir sus cuotas quema cuota diaria (100 req/día en el plan Free)
            # para nada: en una jornada normal hay 200+ partidos programados.
            history = team_history_counts(db, {m.home_team_id for m in matches} | {m.away_team_id for m in matches})
            eligible = [m for m in matches
                        if min(history[m.home_team_id], history[m.away_team_id]) >= settings.min_team_history_matches]
            print(
                f"{len(matches)} partidos programados, {len(eligible)} con historial suficiente "
                f"(>={settings.min_team_history_matches} partidos por equipo). Se piden cuotas solo de esos."
            )
            matches = eligible

        if fresh_hours is not None:
            fresh = [m for m in matches
                     if (last := last_odds_at(db, m.id, snapshot_type)) is not None and now - last < timedelta(hours=fresh_hours)]
            if fresh:
                print(f"{len(fresh)} ya tienen cuotas de las últimas {fresh_hours:g} h: no se vuelven a pedir.")
            matches = [m for m in matches if m not in fresh]

        matches = prioritize(db, matches)
        left = odds_budget_left() if budget else 10_000
        if limit is not None:
            left = min(left, limit)
        if not matches or left <= 0:
            print("Ningún partido necesita cuotas nuevas: no se gasta cuota de API." if not matches
                  else f"Tope diario de cuotas alcanzado (odds_daily_budget={settings.odds_daily_budget}).")
            return 0

        recorded_at = datetime.now(timezone.utc)
        with APIFootballClient() as client:
            # 1) Por liga: una consulta trae todos los partidos de esa liga en el día.
            covered, spent, inserted = (set(), 0, 0) if not LEAGUE_MODE else fetch_by_league(
                db, client, matches, date, snapshot_type, recorded_at, left)
            total_inserted += inserted
            left -= spent
            # 2) Lo que no salió por liga, partido por partido, con lo que quede del tope.
            rest = [m for m in matches if m.id not in covered]
            if len(rest) > left:
                print(f"{len(rest)} partidos sin cuotas todavía; el tope diario deja {left} consultas "
                      f"(odds_daily_budget={settings.odds_daily_budget}): primero Colombia y las ligas con "
                      "tiros/faltas/tarjetas en tus casas.")
            for match in rest[:max(left, 0)]:
                try:
                    odds_results = client.get_odds(fixture_id=match.api_match_id)
                except APIFootballError as exc:
                    print(f"  [!] cuotas del partido {match.id}: {exc}")
                    if "limit" in str(exc).lower():
                        print("Cuota de la API agotada: se guarda lo traído hasta aquí.")
                        break
                    continue
                for odds_payload in odds_results:
                    total_inserted += upsert_odds_for_match(db, match.id, odds_payload, snapshot_type, recorded_at)
                db.commit()   # lo traído queda guardado aunque la corrida se corte
    finally:
        db.close()
    return total_inserted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument(
        "--snapshot-type", required=True, choices=["OPENING", "LIVE", "CLOSING"],
    )
    parser.add_argument(
        "--all-matches", action="store_true",
        help="Pide cuotas de TODOS los partidos, no solo los que tienen historial suficiente (gasta mucha más cuota)",
    )
    parser.add_argument("--limit", type=int, default=None, help="Tope de partidos a consultar (protege la cuota diaria)")
    parser.add_argument("--fresh-hours", type=float, default=None,
                        help="No volver a pedir las cuotas que tengan menos de estas horas")
    parser.add_argument("--sin-tope", action="store_true",
                        help="Ignora el tope diario de cuotas (odds_daily_budget): gasta lo que haga falta")
    args = parser.parse_args()

    n = sync_odds(args.date, args.snapshot_type, only_with_history=not args.all_matches, limit=args.limit,
                  fresh_hours=args.fresh_hours, budget=not args.sin_tope)
    print(f"Insertadas {n} filas de cuotas ({args.snapshot_type}) para {args.date}")


if __name__ == "__main__":
    main()
