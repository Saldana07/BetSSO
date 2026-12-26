"""Modelo de goles y ganador de las 22 ligas europeas con histórico completo.

Por qué existe (revisión del 26/12/2026): el modelo v1 lee los partidos de la BD,
que tiene un hueco entre 2023 y septiembre de 2026; juzgaba a los equipos por
cómo jugaban en 2023, y además se entrenó con xG que en vivo no llega. Aquí el
estado de los equipos sale de Matches.csv + archivo de football-data (2004 a
hoy, sin huecos), con tiros, tiros a puerta, córners, faltas y tarjetas.

Medido con cuotas reales (338 partidos, sep-dic 2026, entrenado hasta julio):
la distancia con la casa en log-loss pasa de +0.043 a +0.007 en 1X2 (t 1.6) y de
+0.024 a -0.002 en más/menos 2.5 (t -0.2). Casi la empata, NO le gana: sirve para
analizar, no crea ventaja.

Una sola clase (`ClubState`) calcula las variables al entrenar y en vivo, para
que no puedan divergir. `features()` usa solo lo anterior al partido.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta

import joblib
import numpy as np
import pandas as pd

from ml.features.count_stats import (
    COVERED_COUNTRIES, DIVISION_COUNTRY, MODELS_DIR, SPI_SOURCE_TAG, _cutoff, _load_raw, competition_country,
    default_resolver,
)
from ml.features.replay import FeatureReplayer, MatchRecord
from ml.training.train_classifier import FEATURE_COLUMNS

CLUB_MODEL_PATH = MODELS_DIR / "club_goals_v1.joblib"
SINCE = pd.Timestamp("2004-07-01")
STATS = {"g": ("FTHome", "FTAway"), "sh": ("HomeShots", "AwayShots"), "st": ("HomeTarget", "AwayTarget"),
         "fo": ("HomeFouls", "AwayFouls"), "co": ("HomeCorners", "AwayCorners"), "ca": ("HomeCards", "AwayCards")}
SPANS = (10, 40)
MIN_OBS = 5                  # partidos con el dato antes de usar el promedio del equipo
LEAGUE_WINDOW, LEAGUE_MIN = 400, 50
MIN_HISTORY = 10
MAX_AGE_SECONDS = 6 * 3600

_DECAY = {s: 1 - 2 / (s + 1) for s in SPANS}
CLUB_FEATURES = (FEATURE_COLUMNS
                 + [f"{side}_{d}_{k}_{s}" for side in "HA" for k in STATS for d in "fa" for s in SPANS]
                 + [f"L_{k}_{side}" for k in STATS for side in ("Home", "Away")])


def club_frame() -> pd.DataFrame:
    """Todos los partidos con marcador, en orden cronológico."""
    df = _load_raw()
    df = df.dropna(subset=["FTHome", "FTAway"])
    df = df[df["MatchDate"] >= SINCE].copy()
    for cols in (*STATS.values(), ("HomeYellow", "AwayYellow"), ("HomeRed", "AwayRed")):
        for c in cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
    df["HomeCards"] = df["HomeYellow"] + 2 * df["HomeRed"]
    df["AwayCards"] = df["AwayYellow"] + 2 * df["AwayRed"]
    keep = ["Division", "MatchDate", "home_key", "away_key", *[c for cols in STATS.values() for c in cols]]
    return df[keep].sort_values(["MatchDate", "Division", "home_key"], kind="stable").reset_index(drop=True)


class ClubState:
    """Estado de los equipos partido a partido (Elo, forma, medias que decaen)."""

    def __init__(self):
        self.replayer = FeatureReplayer()
        # equipo -> {(sentido, estadística, ventana): [suma ponderada, peso, n]}
        self.team: dict = defaultdict(dict)
        self.league: dict = defaultdict(lambda: deque(maxlen=LEAGUE_WINDOW))
        self.division: dict[str, str] = {}
        self.last_date: pd.Timestamp | None = None

    @staticmethod
    def _record(div, home, away, when, hg=0, ag=0) -> MatchRecord:
        return MatchRecord(div, home, away, pd.Timestamp(when).to_pydatetime(), int(hg), int(ag))

    def features(self, div: str, home: str, away: str, when) -> dict[str, float]:
        f = self.replayer.features(self._record(div, home, away, when))
        out = {c: f[c] for c in FEATURE_COLUMNS}
        for side, team in (("H", home), ("A", away)):
            st = self.team.get(team, {})
            for k in STATS:
                for d in "fa":
                    for s in SPANS:
                        num, den, n = st.get((d, k, s), (0.0, 0.0, 0))
                        out[f"{side}_{d}_{k}_{s}"] = num / den if n >= MIN_OBS else np.nan
        for k in STATS:
            for side in ("Home", "Away"):
                values = self.league.get((div, k, side), ())
                out[f"L_{k}_{side}"] = sum(values) / len(values) if len(values) >= LEAGUE_MIN else np.nan
        out["_history"] = min(f["_home_history"], f["_away_history"])
        out["_home_history"], out["_away_history"] = f["_home_history"], f["_away_history"]
        return out

    def update(self, div: str, home: str, away: str, when, stats: dict[str, tuple[float, float]]) -> None:
        hg, ag = stats["g"]
        self.replayer.update(self._record(div, home, away, when, hg, ag))
        for k, (h, a) in stats.items():
            if h != h or a != a:      # NaN: sin el dato, el promedio no se mueve
                continue
            for team, own, rival in ((home, h, a), (away, a, h)):
                st = self.team[team]
                for d, v in (("f", own), ("a", rival)):
                    for s in SPANS:
                        num, den, n = st.get((d, k, s), (0.0, 0.0, 0))
                        st[(d, k, s)] = (num * _DECAY[s] + v, den * _DECAY[s] + 1.0, n + 1)
            self.league[(div, k, "Home")].append(h)
            self.league[(div, k, "Away")].append(a)
        self.division[home] = self.division[away] = div
        self.last_date = pd.Timestamp(when)

    def advance(self, rows, until: pd.Timestamp | None = None, start: int = 0) -> int:
        """Incorpora filas de club_frame() desde `start` hasta antes de `until`."""
        i = start
        while i < len(rows) and (until is None or rows[i].MatchDate < until):
            r = rows[i]
            self.update(r.Division, r.home_key, r.away_key, r.MatchDate,
                        {k: (getattr(r, h), getattr(r, a)) for k, (h, a) in STATS.items()})
            i += 1
        return i


@dataclass
class ClubPrediction:
    probs: tuple[float, float, float]     # local, empate, visitante
    lambda_home: float
    lambda_away: float
    home_history: int
    away_history: int
    elo_diff: float


def recent_results(db, resolver, last_by_division: dict[str, pd.Timestamp]) -> pd.DataFrame:
    """Marcadores de liga de la BD posteriores al último partido del histórico en
    su división (el archivo llega con días de retraso). Solo goles: la API no
    cuenta los tiros igual que football-data."""
    from sqlalchemy import select

    from app.models import League, Match

    if not last_by_division:
        return pd.DataFrame()
    since = min(d for d in last_by_division.values())
    since = max(since, max(last_by_division.values()) - timedelta(days=120))
    rows = []
    for m in db.execute(select(Match).join(League, Match.league_id == League.id).where(
            Match.status == "FINISHED", Match.home_goals.isnot(None), Match.away_goals.isnot(None),
            Match.kickoff_utc >= since.tz_localize("UTC"),
            League.country.in_(COVERED_COUNTRIES | {SPI_SOURCE_TAG}))).scalars():
        country = competition_country(m.league.name, m.league.country)
        h, a = resolver.resolve(m.home_team.name, country), resolver.resolve(m.away_team.name, country)
        if h is None or a is None:
            continue
        div = resolver.last_division[h]
        day = _cutoff(m.kickoff_utc)
        if resolver.last_division[a] != div or DIVISION_COUNTRY.get(div) != country or day <= last_by_division[div]:
            continue
        rows.append({"Division": div, "MatchDate": day, "home_key": h, "away_key": a,
                     "FTHome": float(m.home_goals), "FTAway": float(m.away_goals)})
    return pd.DataFrame(rows)


class ClubModel:
    """Modelo entrenado + estado de los equipos, listo para predecir."""

    def __init__(self, path=CLUB_MODEL_PATH):
        self.bundle = joblib.load(path) if path.exists() else None
        self._lock = threading.RLock()
        self._rows: list = []
        self._full: ClubState | None = None
        self._walker: tuple[ClubState, int, pd.Timestamp] | None = None
        self._built = 0.0
        self.resolver = None

    @property
    def available(self) -> bool:
        return self.bundle is not None

    def _build(self, db) -> None:
        self.resolver = default_resolver()
        df = club_frame()
        extra = recent_results(db, self.resolver, df.groupby("Division")["MatchDate"].max().to_dict())
        if len(extra):
            df = pd.concat([df, extra], ignore_index=True).sort_values(
                ["MatchDate", "Division", "home_key"], kind="stable")
        self._rows = list(df.itertuples(index=False))
        self._full = ClubState()
        self._full.advance(self._rows)
        self._walker = None
        self._built = time.monotonic()

    def _state(self, day: pd.Timestamp) -> ClubState:
        """Estado con lo jugado ANTES de `day` (partidos ya jugados: se rehace hasta esa fecha)."""
        if self._full.last_date is None or day > self._full.last_date:
            return self._full
        if self._walker is None or self._walker[2] > day:
            self._walker = (ClubState(), 0, day)
        state, i, _ = self._walker
        i = state.advance(self._rows, until=day, start=i)
        self._walker = (state, i, day)
        return state

    def predict(self, db, match) -> ClubPrediction | None:
        """None si el partido no es de una liga cubierta o falta historial: ahí sigue el modelo v1."""
        if not self.available or match.league is None:
            return None
        country = competition_country(match.league.name, match.league.country)
        if country not in COVERED_COUNTRIES:
            return None
        with self._lock:
            if self._full is None or time.monotonic() - self._built > MAX_AGE_SECONDS:
                self._build(db)
            home = self.resolver.resolve(match.home_team.name, country)
            away = self.resolver.resolve(match.away_team.name, country)
            if home is None or away is None or home == away:
                return None
            day = _cutoff(match.kickoff_utc)
            state = self._state(day)
            div = state.division.get(home)
            # Copas entre divisiones: el Elo de dos divisiones no es comparable.
            if div is None or state.division.get(away) != div:
                return None
            f = state.features(div, home, away, day)
        if f["_history"] < MIN_HISTORY:
            return None
        p, lh, la = predict_bundle(self.bundle, pd.DataFrame([f])[CLUB_FEATURES])
        return ClubPrediction((float(p[0, 0]), float(p[0, 1]), float(p[0, 2])), float(lh[0]), float(la[0]),
                              f["_home_history"], f["_away_history"], f["elo_diff"])


def predict_bundle(bundle: dict, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (bundle["result"].predict_proba(X), np.clip(bundle["home"].predict(X), 0.05, None),
            np.clip(bundle["away"].predict(X), 0.05, None))
