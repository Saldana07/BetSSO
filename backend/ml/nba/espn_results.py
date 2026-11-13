"""Resultados de la NBA desde ESPN cuando nba.com no responde.

Desde el 12/11/2026 cdn.nba.com contesta 403 "Access Denied" (bloqueo de su
CDN, con cualquier cabecera) y stats.nba.com no responde. ESPN sí: de su
marcador y su planilla sale lo mismo que se usaba de nba.com:

  - estado, hora y marcador de cada partido (calendario);
  - tiros de campo, tiros libres, rebotes ofensivos y pérdidas por equipo (el
    modelo de ritmo y eficiencia);
  - minutos, puntos, rebotes, asistencias y triples por jugador (liquidar las
    líneas de jugadores).

Los partidos se emparejan con los de la base (ids de nba.com) por fecha y
apodo de los equipos; los jugadores, por nombre con los de cada equipo.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NbaGame, NbaPlayer, NbaPlayerGame
from ml.nba import sources
from ml.nba.player_sources import match_player
from ml.nba.store import nickname, upsert_player_games

STATUS = {"pre": "SCHEDULED", "in": "LIVE", "post": "FINISHED"}


def espn_status(event: dict) -> str:
    st = event["status"]["type"]
    if st.get("name") == "STATUS_POSTPONED":
        return "POSTPONED"
    if st.get("completed"):
        return "FINISHED"
    return STATUS.get(st.get("state"), "SCHEDULED")


def _made_attempted(value: str) -> tuple[int, int] | None:
    try:
        made, att = value.split("-")
        return int(made), int(att)
    except (AttributeError, ValueError):
        return None


def team_box(team: dict) -> dict:
    """{fga, fta, oreb, tov} de las estadísticas de equipo de la planilla."""
    stats = {s["name"]: s.get("displayValue") for s in team.get("statistics", [])}
    out = {}
    fg = _made_attempted(stats.get("fieldGoalsMade-fieldGoalsAttempted", ""))
    ft = _made_attempted(stats.get("freeThrowsMade-freeThrowsAttempted", ""))
    if fg:
        out["fga"] = fg[1]
    if ft:
        out["fta"] = ft[1]
    for key, name in (("oreb", "offensiveRebounds"), ("tov", "turnovers")):
        try:
            out[key] = int(stats[name])
        except (KeyError, TypeError, ValueError):
            pass
    return out


def player_lines(team: dict) -> list[dict]:
    """[{name, minutes, pts, reb, ast, fg3m}] de los que jugaron."""
    out = []
    for block in team.get("statistics", []):
        keys = block.get("keys") or block.get("names") or []
        for a in block.get("athletes", []):
            if a.get("didNotPlay") or not a.get("stats"):
                continue
            row = dict(zip(keys, a["stats"]))
            try:
                minutes = float(row.get("minutes") or 0)
                three = _made_attempted(row.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", ""))
                out.append({"name": a["athlete"]["displayName"], "minutes": minutes, "pts": int(row["points"]),
                            "reb": int(row["rebounds"]), "ast": int(row["assists"]), "fg3m": three[0] if three else 0})
            except (KeyError, TypeError, ValueError):
                continue
    return out


def _find_game(db: Session, event: dict) -> NbaGame | None:
    comp = event["competitions"][0]
    side = {c["homeAway"]: nickname(c["team"]["displayName"]) for c in comp["competitors"]}
    when = datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
    for g in db.execute(select(NbaGame).where(NbaGame.tipoff_utc.between(when - timedelta(hours=14),
                                                                          when + timedelta(hours=14)))).scalars():
        if nickname(g.home_team.name) == side.get("home") and nickname(g.away_team.name) == side.get("away"):
            return g
    return None


def _team_players(db: Session, team_id: int) -> dict[int, str]:
    """Jugadores que alguna vez jugaron con ese equipo (para emparejar nombres)."""
    rows = db.execute(select(NbaPlayer.id, NbaPlayer.name).join(NbaPlayerGame, NbaPlayerGame.player_id == NbaPlayer.id)
                      .where(NbaPlayerGame.team_id == team_id).distinct()).all()
    return dict(rows)


def store_box(db: Session, g: NbaGame, summary: dict) -> int:
    """Estadísticas de equipo y jugadores de un partido terminado. Filas de jugadores guardadas."""
    rows = []
    by_nick = {nickname(t["team"]["displayName"]): t for t in summary.get("boxscore", {}).get("teams", [])}
    for side, team_id, name in (("home", g.home_team_id, g.home_team.name), ("away", g.away_team_id, g.away_team.name)):
        box = team_box(by_nick.get(nickname(name), {}))
        for k, v in box.items():
            setattr(g, f"{side}_{k}", v)
    players = {nickname(t["team"]["displayName"]): t for t in summary.get("boxscore", {}).get("players", [])}
    for team_id, name in ((g.home_team_id, g.home_team.name), (g.away_team_id, g.away_team.name)):
        roster = _team_players(db, team_id)
        for line in player_lines(players.get(nickname(name), {})):
            pid = match_player(line["name"], roster) if roster else None
            if pid is None:
                continue   # sin id de nba.com no se puede usar (las líneas de las casas usan esos ids)
            rows.append({"game_id": g.id, "player_id": pid, "player_name": roster[pid], "team_id": team_id, **{
                k: line[k] for k in ("minutes", "pts", "reb", "ast", "fg3m")}})
    return upsert_player_games(db, rows) if rows else 0


def update_from_espn(db: Session, today: date, days_back: int = 3, days_ahead: int = 1) -> str:
    """Estado, hora y marcador de los partidos de estos días; planilla de los terminados que no la tengan."""
    seen = finished = box = players = 0
    has_players = set(db.execute(select(NbaPlayerGame.game_id).distinct()).scalars())
    for d in (today + timedelta(days=k) for k in range(-days_back, days_ahead + 1)):
        try:
            events = sources.fetch_espn_scoreboard(d)
        except RuntimeError as exc:
            print(f"  [!] ESPN {d}: {exc}")
            continue
        for e in events:
            g = _find_game(db, e)
            if g is None:
                continue
            seen += 1
            g.tipoff_utc = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(timezone.utc)
            status = espn_status(e)
            if status != "FINISHED":
                if g.status != "FINISHED":
                    g.status = status
                continue
            comp = {c["homeAway"]: c for c in e["competitions"][0]["competitors"]}
            g.status = "FINISHED"
            g.home_pts, g.away_pts = int(comp["home"]["score"]), int(comp["away"]["score"])
            finished += 1
            if g.home_fga is None or g.id not in has_players:
                try:
                    summary = sources._get(f"{sources.ESPN_SITE}/summary", params={"event": e["id"]})
                except RuntimeError as exc:
                    print(f"  [!] planilla ESPN {e['id']}: {exc}")
                    continue
                db.flush()
                players += store_box(db, g, summary)
                box += 1
        db.commit()
    return f"ESPN: {seen} partidos al día ({finished} terminados), planillas nuevas {box} ({players} filas de jugadores)"
