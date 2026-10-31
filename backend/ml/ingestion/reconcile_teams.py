"""Reconcilia identidades entre los equipos sincronizados desde API-Football
(partidos de hoy) y los equipos del histórico de FiveThirtyEight, para que un
partido de hoy herede el Elo y la forma acumulados de años anteriores.

El problema que resuelve: `sync_fixtures.py` crea filas nuevas en `teams`
para cada equipo de API-Football, sin relación con las filas del histórico
(fuentes distintas, sin IDs compartidos). Resultado: los partidos de hoy
arrancan con Elo 1500 y cero forma, y el modelo solo puede devolver la tasa
base de la población. Al repuntar los partidos de hoy hacia los equipos y
ligas canónicos (los del histórico), el modelo recupera años de señal real.

*** ADVERTENCIA SOBRE ANTIGÜEDAD ***
El histórico de 538 termina en junio de 2023. Heredar ese Elo en 2026
significa usar una estimación con ~3 años de desactualización (cambios de
plantilla, ascensos/descensos). Es mucho mejor que nada — la calidad de un
club es bastante persistente — pero NO equivale a un Elo al día. Los equipos
que no existían en primera división en 2023 (ej. ascendidos después)
simplemente no se reconcilian y siguen sin historial, que es lo correcto.

Uso:
    python -m ml.ingestion.reconcile_teams               # dry-run (no escribe nada)
    python -m ml.ingestion.reconcile_teams --apply       # aplica los cambios
"""
import argparse
import re
import unicodedata

from sqlalchemy import func, or_, select

from app.database import SessionLocal
from app.models import League, Match, Team
from ml.ingestion.import_fivethirtyeight_spi import SOURCE_TAG

# Ligas de API-Football (nombre, país) -> nombre de la liga equivalente en el
# histórico de 538. Solo se listan las que realmente se solapan; el resto de
# ligas de hoy no tiene histórico y debe quedarse sin reconciliar.
LEAGUE_MAP = {
    ("Liga Profesional Argentina", "Argentina"): "Argentina Primera Division",
    ("Serie A", "Brazil"): "Brasileiro Série A",
    ("Premier League", "England"): "Barclays Premier League",
    ("La Liga", "Spain"): "Spanish Primera Division",
    ("Serie A", "Italy"): "Italy Serie A",
    ("Bundesliga", "Germany"): "German Bundesliga",
    ("Ligue 1", "France"): "French Ligue 1",
    ("Primeira Liga", "Portugal"): "Portuguese Liga",
    ("Eredivisie", "Netherlands"): "Dutch Eredivisie",
    ("Major League Soccer", "USA"): "Major League Soccer",
    ("Liga MX", "Mexico"): "Mexican Primera Division Torneo Apertura",
}


# Alias para clubes que las dos fuentes escriben distinto (no basta con
# normalizar acentos). Clave: nombre normalizado en API-Football; valor:
# nombre normalizado en el histórico de 538.
TEAM_ALIASES = {
    "inter": "internazionale",
    "sc braga": "braga",
    "leeds": "leeds united",
    "guadalajara chivas": "guadalajara",
    "bayern munchen": "bayern munich",
    "union berlin": "1. fc union berlin",
    "monaco": "as monaco",
    # Mismo club, otro nombre en la API (al 30/10 no se emparejaban y salían sin historial).
    "tottenham": "tottenham hotspur",
    "brighton": "brighton and hove albion",
    "paris saint germain": "paris saint-germain",
    "rennes": "stade rennes",
    "fsv mainz 05": "mainz",
    "fc schalke 04": "schalke 04",
    "ipswich": "ipswich town",
    "coventry": "coventry city",
    "estac troyes": "troyes",
    "sc paderborn 07": "sc paderborn",
    "u.n.a.m. - pumas": "pumas unam",
    "estoril": "estoril praia",
    # Equipos de copas europeas (aparecen vía Champions/Europa League)
    "1899 hoffenheim": "tsg hoffenheim",
    "red bull salzburg": "fc salzburg",
    "bournemouth": "afc bournemouth",
    "nec nijmegen": "nec",
    "plzen": "viktoria plzen",
    "union st. gilloise": "union saint gilloise",
    # Segundas divisiones (al 30/10 salían "sin historial" y no se pedían sus cuotas).
    "wolves": "wolverhampton",
    "qpr": "queens park rangers",
    "hertha bsc": "hertha berlin",
    "west brom": "west bromwich albion",
    "sheffield utd": "sheffield united",
    "sheffield wed": "sheffield wednesday",
}


def normalize(name: str) -> str:
    """Quita acentos, pasa a minúsculas y colapsa espacios, para que
    'Huracán' y 'Huracan' se reconozcan como el mismo club."""
    stripped = unicodedata.normalize("NFKD", name)
    stripped = "".join(c for c in stripped if not unicodedata.combining(c))
    return " ".join(stripped.lower().split())


def reconcile(apply_changes: bool = False) -> dict:
    db = SessionLocal()
    stats = {"leagues_matched": 0, "teams_matched": 0, "teams_unmatched": 0, "matches_repointed": 0, "teams_merged": 0}
    try:
        for (live_name, live_country), historical_name in LEAGUE_MAP.items():
            live_league = db.execute(
                select(League).where(League.name == live_name, League.country == live_country)
            ).scalar_one_or_none()
            historical_league = db.execute(
                select(League).where(League.name == historical_name, League.country == SOURCE_TAG)
            ).scalar_one_or_none()

            if live_league is None or historical_league is None:
                continue
            stats["leagues_matched"] += 1

            historical_teams = db.execute(
                select(Team).where(Team.league_id == historical_league.id)
            ).scalars().all()
            by_normalized = {normalize(t.name): t for t in historical_teams}

            live_teams = db.execute(select(Team).where(Team.league_id == live_league.id)).scalars().all()

            for live_team in live_teams:
                key = normalize(live_team.name)
                key = TEAM_ALIASES.get(key, key)
                canonical = by_normalized.get(key)
                if canonical is None:
                    stats["teams_unmatched"] += 1
                    print(f"  [sin match] {live_league.name}: '{live_team.name}' (sin histórico, se queda sin señal)")
                    continue

                stats["teams_matched"] += 1
                print(f"  [match] '{live_team.name}' -> histórico id={canonical.id}")

                if not apply_changes:
                    continue

                # Repunta los partidos del equipo "vivo" hacia el equipo canónico
                # y hacia la liga canónica, para que compute_pre_match_features
                # (que consulta por league_id) vea todo el histórico.
                for match in db.execute(
                    select(Match).where(Match.home_team_id == live_team.id)
                ).scalars().all():
                    match.home_team_id = canonical.id
                    match.league_id = historical_league.id
                    stats["matches_repointed"] += 1
                for match in db.execute(
                    select(Match).where(Match.away_team_id == live_team.id)
                ).scalars().all():
                    match.away_team_id = canonical.id
                    match.league_id = historical_league.id
                    stats["matches_repointed"] += 1

                # Hace la reconciliación PERSISTENTE: el equipo canónico hereda el
                # api_team_id, así el próximo sync_fixtures lo encuentra directo y
                # no vuelve a crear el duplicado (antes había que re-ejecutar esto
                # tras cada sync o los picks perdían el historial en silencio).
                if live_team.api_team_id is not None and canonical.api_team_id is None:
                    api_id = live_team.api_team_id
                    live_team.api_team_id = None
                    db.flush()  # libera la restricción única antes de reasignar
                    canonical.api_team_id = api_id
                    db.delete(live_team)
                    stats["teams_merged"] += 1

            # Lo mismo para la liga: con el api_league_id en la liga canónica, los
            # partidos nuevos nacen ya en el namespace del histórico.
            if apply_changes and live_league.api_league_id is not None and historical_league.api_league_id is None:
                api_id = live_league.api_league_id
                live_league.api_league_id = None
                db.flush()
                historical_league.api_league_id = api_id
                db.flush()
                still_referenced = db.execute(
                    select(func.count(Team.id)).where(Team.league_id == live_league.id)
                ).scalar_one() or db.execute(
                    select(func.count(Match.id)).where(Match.league_id == live_league.id)
                ).scalar_one()
                if not still_referenced:
                    db.delete(live_league)

        # --- Segunda pasada: competiciones NO mapeadas (copas, Champions, Europa League) ---
        # La primera pasada solo cruza equipos dentro de una liga mapeada, así que
        # un equipo que aparece hoy únicamente en Europa League (Hoffenheim, Ajax
        # en copa) nunca se reconciliaba y llegaba con historial 0. Aquí se cruza
        # por nombre contra TODO el histórico y se prefiere la fila con más
        # partidos (su liga doméstica), que es la que carga el historial útil.
        stats["cup_teams_merged"] = _reconcile_unmapped_competitions(db, apply_changes, stats)
        stats["duplicates_merged"] = _merge_duplicates_in_historical_leagues(db, apply_changes)
        stats["country_merged"] = _merge_live_teams_by_country(db, apply_changes)
        stats["club_rows_merged"] = _merge_same_club_rows(db, apply_changes)

        if apply_changes:
            db.commit()
        else:
            db.rollback()
    finally:
        db.close()
    return stats


# Nombres que designan clubes DISTINTOS en varios países: cruzarlos por nombre
# fusionaría, por ejemplo, el Nacional de Uruguay con el de Portugal.
AMBIGUOUS_NAMES = {
    "nacional", "olimpia", "independiente", "universitario", "sporting", "athletic",
    "national", "liverpool", "barcelona", "everton", "arsenal", "america", "atletico",
    "juventud", "real", "deportivo", "union", "racing", "estudiantes", "san lorenzo", "platense",
    # Otro club con nombre que solo se amplía: San Diego FC (MLS 2025) no es el
    # San Diego Loyal; el Central Córdoba de la Primera C es el de Rosario.
    "san diego", "central cordoba",
}


# Países UEFA tal como los escribe API-Football: un club del histórico que solo
# aparece en copas europeas (país "World") solo se cruza con equipos de aquí.
UEFA_COUNTRIES = {
    "England", "Scotland", "Wales", "Northern-Ireland", "Ireland", "Spain", "Italy", "Germany", "France",
    "Portugal", "Netherlands", "Belgium", "Switzerland", "Austria", "Czech-Republic", "Slovakia", "Poland",
    "Hungary", "Romania", "Bulgaria", "Serbia", "Croatia", "Slovenia", "Bosnia", "Montenegro", "Albania",
    "Kosovo", "Macedonia", "North-Macedonia", "Greece", "Turkey", "Cyprus", "Israel", "Ukraine", "Belarus",
    "Moldova", "Russia", "Georgia", "Armenia", "Azerbaijan", "Kazakhstan", "Denmark", "Sweden", "Norway",
    "Finland", "Iceland", "Faroe-Islands", "Estonia", "Latvia", "Lithuania", "Luxembourg", "Malta", "Andorra",
    "San-Marino", "Gibraltar", "Liechtenstein",
}
INTERNATIONAL = {"World", "Europe"}


def same_country(canonical_league: League, live_country: str | None) -> bool:
    """¿Puede el equipo de la API (liga de `live_country`) ser el club del
    histórico? Sin esto se cruzaron homónimos de otros países: Aston Villa con
    el de Antigua y Barbuda, Levante con uno de la 3ª griega, Santos con el de
    Perú, River Plate con el de Aruba, Porto con uno de Brasil..."""
    from ml.features.count_stats import competition_country
    if live_country in INTERNATIONAL:
        return True
    home = competition_country(canonical_league.name, canonical_league.country)
    if home and home not in INTERNATIONAL:
        return live_country == home
    return live_country in UEFA_COUNTRIES


def _reconcile_unmapped_competitions(db, apply_changes: bool, stats: dict) -> int:
    from sqlalchemy import func as _f

    historical_by_key: dict[str, list[tuple[Team, int]]] = {}
    hist_rows = db.execute(
        select(Team, _f.count(Match.id))
        .join(League, Team.league_id == League.id)
        .outerjoin(Match, or_(Match.home_team_id == Team.id, Match.away_team_id == Team.id))
        .where(League.country == SOURCE_TAG)
        .group_by(Team.id)
    ).all()
    for team, n in hist_rows:
        historical_by_key.setdefault(normalize(team.name), []).append((team, n))
    leagues = {lg.id: lg for lg in db.execute(select(League)).scalars().all()}

    live_teams = db.execute(
        select(Team).join(League, Team.league_id == League.id)
        .where(League.country != SOURCE_TAG, Team.api_team_id.isnot(None))
    ).scalars().all()

    merged = 0
    for live in live_teams:
        raw = normalize(live.name)
        key = TEAM_ALIASES.get(raw, raw)
        # Los guardas de ambigüedad/longitud se aplican al nombre ORIGINAL: un
        # alias explícito ya es una decisión humana (ej. 'nec nijmegen' -> 'nec').
        if raw not in TEAM_ALIASES and (raw in AMBIGUOUS_NAMES or len(raw) < 5):
            continue
        candidates = historical_by_key.get(key)
        if not candidates:
            continue
        canonical, n_matches = max(candidates, key=lambda c: c[1])
        if canonical.api_team_id is not None or n_matches == 0:
            continue
        live_league = leagues.get(live.league_id)
        if not same_country(leagues[canonical.league_id], live_league.country if live_league else None):
            continue
        print(f"  [copa] '{live.name}' -> histórico '{canonical.name}' id={canonical.id} ({n_matches} partidos)")
        if not apply_changes:
            merged += 1
            continue

        # Repunta SOLO los equipos: el partido conserva su liga (Europa League
        # sigue siendo Europa League; el promedio de goles de referencia sale de ahí).
        for m in db.execute(select(Match).where(Match.home_team_id == live.id)).scalars().all():
            m.home_team_id = canonical.id
        for m in db.execute(select(Match).where(Match.away_team_id == live.id)).scalars().all():
            m.away_team_id = canonical.id
        api_id = live.api_team_id
        live.api_team_id = None
        db.flush()
        canonical.api_team_id = api_id
        db.delete(live)
        merged += 1
    return merged


def _merge_duplicates_in_historical_leagues(db, apply_changes: bool) -> int:
    """Tercera pasada: duplicados DENTRO de una liga del histórico.

    Tras la primera reconciliación, la liga de API-Football se fusiona con la
    del histórico (hereda su api_league_id), así que los equipos que la API
    trae DESPUÉS nacen ya dentro de la liga del histórico, con el mismo nombre
    que su fila de 538, y la primera pasada (que busca la liga de la API) ya no
    los ve. Al 30/10 había 105: Dortmund, Milan, Napoli, Benfica, la MLS...
    con 0-2 partidos, así que "sin historial": ni cuotas ni análisis.

    Se fusiona cada fila con api_team_id en la fila de 538 del mismo nombre
    (normalizado o por alias) y sin api_team_id: hereda sus partidos y el id."""
    from ml.features.count_stats import competition_country

    hist_leagues = db.execute(select(League).where(League.country == SOURCE_TAG)).scalars().all()
    # Filas del histórico sin api_team_id, por país y nombre: un ascendido
    # (Ipswich, Paderborn, Le Havre) aparece en la liga de primera pero su
    # historial está en la de segunda del mismo país.
    by_country: dict[tuple[str, str], list[Team]] = {}
    for lg in hist_leagues:
        country = competition_country(lg.name, lg.country)
        if not country or country in INTERNATIONAL:
            continue
        for t in db.execute(select(Team).where(Team.league_id == lg.id, Team.api_team_id.is_(None))).scalars().all():
            raw = normalize(t.name)
            by_country.setdefault((country, TEAM_ALIASES.get(raw, raw)), []).append(t)
    played: dict[int, int] = {}
    for col in (Match.home_team_id, Match.away_team_id):
        for tid, n in db.execute(select(col, func.count()).where(Match.status == "FINISHED").group_by(col)).all():
            played[tid] = played.get(tid, 0) + n
    merged = 0
    for league in hist_leagues:
        teams_here = db.execute(select(Team).where(Team.league_id == league.id)).scalars().all()
        by_key: dict[str, list[Team]] = {}
        for team in teams_here:
            raw = normalize(team.name)
            by_key.setdefault(TEAM_ALIASES.get(raw, raw), []).append(team)
        pairs: list[tuple[Team, Team]] = []
        for key, teams in by_key.items():
            canonical = [t for t in teams if t.api_team_id is None]
            live = [t for t in teams if t.api_team_id is not None]
            if len(canonical) == 1 and len(live) == 1:
                pairs.append((live[0], canonical[0]))
            elif not canonical and len(live) == 1 and played.get(live[0].id, 0) < 10:
                # Solo filas que trajo la API sin historial (un ascendido); dos
                # filas del histórico del mismo club en dos divisiones no se tocan.
                country = competition_country(league.name, league.country)
                # El mismo club puede tener filas en varias divisiones del país
                # (Ipswich en Championship y League One): la de más partidos.
                elsewhere = [t for t in by_country.get((country, key), []) if t.api_team_id is None]
                if elsewhere:
                    pairs.append((live[0], max(elsewhere, key=lambda t: played.get(t.id, 0))))
        for live, canonical in pairs:
            print(f"  [duplicado] {league.name}: '{live.name}' (id={live.id}) -> histórico '{canonical.name}' id={canonical.id}")
            merged += 1
            if not apply_changes:
                continue
            for m in db.execute(select(Match).where(Match.home_team_id == live.id)).scalars().all():
                m.home_team_id = canonical.id
            for m in db.execute(select(Match).where(Match.away_team_id == live.id)).scalars().all():
                m.away_team_id = canonical.id
            api_id = live.api_team_id
            live.api_team_id = None
            db.flush()
            canonical.api_team_id = api_id
            db.delete(live)
            db.flush()
    return merged


# Filiales, juveniles y femeninos: nunca se unen al club mayor.
_NOT_FIRST_TEAM = re.compile(r"\b(u\d{2}|w|ii|iii|b|women|reserves?|youth)$")


def _match_name(key: str, candidates: dict[str, list[Team]]) -> list[Team]:
    """Filas del histórico del mismo club: nombre igual (o alias) o, si no, un
    único nombre que solo amplía el de la API ("derby" -> "derby county")."""
    if key in candidates:
        return candidates[key]
    longer = [name for name in candidates if name.startswith(key + " ")]
    return candidates[longer[0]] if len(longer) == 1 and key not in AMBIGUOUS_NAMES else []


def _merge_live_teams_by_country(db, apply_changes: bool) -> int:
    """Cuarta pasada: equipos de la API SIN historial (menos de 10 partidos) en
    cualquier liga del país, unidos a la fila del histórico del mismo club.

    Las pasadas anteriores solo miran las primeras divisiones mapeadas y la
    liga de 538 equivalente. Al 30/10, en Championship, League One, 2.
    Bundesliga, Serie B... la API traía "Wolves", "QPR", "Derby", "Hertha BSC"
    con 0-1 partidos mientras su historial estaba en otra fila: sync_odds ni
    pedía sus cuotas (156 partidos de ligas grandes en 40 h, 15 con cuotas).
    Si el club tiene filas en varias divisiones, la del partido más reciente."""
    from ml.features.count_stats import competition_country

    played: dict[int, int] = {}
    last: dict[int, object] = {}
    for col in (Match.home_team_id, Match.away_team_id):
        for tid, n, mx in db.execute(select(col, func.count(), func.max(Match.kickoff_utc))
                                     .where(Match.status == "FINISHED").group_by(col)).all():
            played[tid] = played.get(tid, 0) + n
            last[tid] = max(last.get(tid, mx), mx)
    hist: dict[str, dict[str, list[Team]]] = {}
    for lg in db.execute(select(League).where(League.country == SOURCE_TAG)).scalars().all():
        country = competition_country(lg.name, lg.country)
        if not country or country in INTERNATIONAL:
            continue
        for t in db.execute(select(Team).where(Team.league_id == lg.id, Team.api_team_id.is_(None))).scalars().all():
            if played.get(t.id, 0) >= 10:
                raw = normalize(t.name)
                hist.setdefault(country, {}).setdefault(TEAM_ALIASES.get(raw, raw), []).append(t)
    merged = 0
    taken: set[int] = set()
    live_teams = db.execute(select(Team).where(Team.api_team_id.isnot(None))).scalars().all()
    for live in live_teams:
        if played.get(live.id, 0) >= 10 or live.league is None:
            continue
        raw = normalize(live.name)
        if _NOT_FIRST_TEAM.search(raw):
            continue
        country = competition_country(live.league.name, live.league.country)
        if not country or country in INTERNATIONAL or country not in hist:
            continue
        options = _match_name(TEAM_ALIASES.get(raw, raw), hist[country])
        if not options:
            continue
        canonical = max(options, key=lambda t: (last.get(t.id) is not None, last.get(t.id) or 0, played.get(t.id, 0)))
        if canonical.api_team_id is not None or canonical.id in taken:
            continue   # ya lo tomó otro equipo de la API
        taken.add(canonical.id)
        print(f"  [país] {live.league.name}: '{live.name}' (id={live.id}, {played.get(live.id, 0)} partidos) -> "
              f"histórico '{canonical.name}' id={canonical.id} ({played.get(canonical.id, 0)} partidos)")
        merged += 1
        if not apply_changes:
            continue
        for m in db.execute(select(Match).where(Match.home_team_id == live.id)).scalars().all():
            m.home_team_id = canonical.id
        for m in db.execute(select(Match).where(Match.away_team_id == live.id)).scalars().all():
            m.away_team_id = canonical.id
        api_id = live.api_team_id
        live.api_team_id = None
        db.flush()
        canonical.api_team_id = api_id
        db.delete(live)
        db.flush()
    return merged


def _merge_same_club_rows(db, apply_changes: bool) -> int:
    """Quinta pasada: un solo registro por club. El histórico de 538 creaba una
    fila por liga (Sunderland: Championship 72, League One 182, Premier 41
    partidos) y el modelo veía historiales partidos o viejos. Se unen las filas
    del mismo país y nombre (o alias) en la que tiene api_team_id o, si no, la
    de más partidos. Medido el 30/10 (166 filas): log-loss del 1X2 en lo jugado
    desde agosto 1.0593 -> 1.0548 (en los partidos afectados 1.112 -> 1.097).
    Si dos filas tienen api_team_id distinto (dos clubes de verdad), no se tocan."""
    from sqlalchemy import update

    from app.models import EloHistory, Injury, TeamMatchStats
    from ml.features.count_stats import competition_country

    played: dict[int, int] = {}
    for col in (Match.home_team_id, Match.away_team_id):
        for tid, n in db.execute(select(col, func.count()).where(Match.status == "FINISHED").group_by(col)).all():
            played[tid] = played.get(tid, 0) + n
    groups: dict[tuple[str, str], list[Team]] = {}
    for team, lg in db.execute(select(Team, League).join(League, Team.league_id == League.id)).all():
        country = competition_country(lg.name, lg.country)
        if not country or country in INTERNATIONAL:
            continue
        raw = normalize(team.name)
        if _NOT_FIRST_TEAM.search(raw) or raw in AMBIGUOUS_NAMES:
            continue
        groups.setdefault((country, TEAM_ALIASES.get(raw, raw)), []).append(team)
    merged = 0
    for (country, key), teams in groups.items():
        if len(teams) < 2 or sum(1 for t in teams if t.api_team_id is not None) > 1:
            continue
        canonical = max(teams, key=lambda t: (t.api_team_id is not None, played.get(t.id, 0)))
        others = [t for t in teams if t.id != canonical.id]
        print(f"  [club] {country} '{canonical.name}' id={canonical.id} <- "
              + ", ".join(f"id={t.id} ({played.get(t.id, 0)})" for t in others))
        merged += len(others)
        if not apply_changes:
            continue
        ids = [t.id for t in others]
        db.execute(update(Match).where(Match.home_team_id.in_(ids)).values(home_team_id=canonical.id))
        db.execute(update(Match).where(Match.away_team_id.in_(ids)).values(away_team_id=canonical.id))
        for model in (TeamMatchStats, EloHistory, Injury):
            db.execute(update(model).where(model.team_id.in_(ids)).values(team_id=canonical.id))
        for t in others:
            db.delete(t)
        db.flush()
    return merged


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Aplica los cambios (por defecto es dry-run)")
    args = parser.parse_args()

    if not args.apply:
        print("DRY-RUN — no se escribe nada. Usa --apply para aplicar.\n")

    stats = reconcile(args.apply)
    print(f"\nLigas reconciliadas:   {stats['leagues_matched']}")
    print(f"Equipos reconciliados: {stats['teams_matched']}")
    print(f"Equipos sin histórico: {stats['teams_unmatched']}")
    print(f"Partidos repuntados:   {stats['matches_repointed']}")
    print(f"Equipos fusionados:    {stats['teams_merged']}  (heredan api_team_id: no se recrean en el próximo sync)")
    print(f"Equipos de copa fusionados: {stats.get('cup_teams_merged', 0)}  (competiciones no mapeadas, cruzados por nombre)")
    print(f"Duplicados fusionados: {stats.get('duplicates_merged', 0)}  (equipos nuevos de la API dentro de una liga del histórico)")
    print(f"Unidos por país:       {stats.get('country_merged', 0)}  (equipos de la API sin historial -> su fila del histórico)")
    print(f"Filas del mismo club:  {stats.get('club_rows_merged', 0)}  (un solo registro por club)")


if __name__ == "__main__":
    main()
