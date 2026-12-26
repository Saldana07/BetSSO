"""Cómputo de features "en vivo" (estado actual de los equipos) para generar
predicciones sobre un partido próximo, y su combinación con los modelos
entrenados para producir probabilidades por mercado.

Reutiliza la MISMA lógica de reconstrucción de Elo/forma/Poisson que
ml/training/build_dataset.py (para que el modelo vea, en producción,
features calculadas exactamente igual que en entrenamiento), pero aplicada
sobre el histórico real hasta HOY en vez de sobre todo el dataset de golpe.

Dos fuentes para goles y ganador (ver `goal_inputs`): las 22 ligas con histórico
completo usan ml/features/club_model.py; el resto, el modelo v1 sobre la BD, que
tiene un hueco de resultados entre 2023 y septiembre de 2026.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
import threading

import joblib
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Match, Odds
from ml.features.count_stats import MODELS_DIR, CountStatModels, competition_country
from ml.features.colombia import ColombiaCountModels, is_colombian, load_colombia_frame
from ml.features.club_model import ClubModel
from ml.features.count_stats_overlay import load_overlay_raw
from ml.features.poisson_xg import extended_market_probabilities
from ml.features.replay import FeatureReplayer, MatchRecord
from ml.training.train_classifier import FEATURE_COLUMNS


# Carpeta de modelos anclada al paquete, no al cwd: la API y los jobs
# deben funcionar igual lanzados desde backend/ o desde la raíz del repo.
DEFAULT_MODEL_DIR = str(MODELS_DIR)


@lru_cache(maxsize=1)
def get_models(model_dir: str = DEFAULT_MODEL_DIR, model_version: str = "v1") -> "TrainedModels":
    """Singleton para la API: cargar los joblib y el CSV de córners (45 MB)
    en cada request sería inaceptable."""
    return TrainedModels(model_dir, model_version)


@dataclass
class MatchContext:
    """Lo que necesita la simulación de Montecarlo, calculado con el estado
    real de los equipos hasta hoy (misma lógica que las predicciones)."""
    lambda_home: float
    lambda_away: float
    home_history: int
    away_history: int
    classifier: dict[str, float]  # {"HOME": p, "DRAW": p, "AWAY": p}


MIN_OUTCOME_PROBABILITY = 0.01   # la calibración isotónica de v1 llegaba a dar 0 % exacto


def floor_probabilities(probs: tuple[float, float, float]) -> tuple[float, float, float]:
    """Ningún resultado de un partido es imposible: mínimo 1 % y suma 1."""
    clipped = [max(p, MIN_OUTCOME_PROBABILITY) for p in probs]
    total = sum(clipped)
    return tuple(p / total for p in clipped)


@dataclass
class GoalInputs:
    probs: tuple[float, float, float]   # local, empate, visitante
    lambda_home: float
    lambda_away: float
    home_history: int
    away_history: int
    elo_diff: float
    n_historical_matches: int = 0
    source: str = "v1"                  # "club" (histórico completo) | "v1" (BD)


def goal_inputs(db: Session, match: Match, models: "TrainedModels") -> GoalInputs:
    """1X2 y goles esperados: el modelo de clubes donde hay histórico completo
    (ml/features/club_model.py) y, si no, el v1 sobre los partidos de la BD."""
    club = models.club.predict(db, match) if models.club is not None else None
    if club is not None:
        return GoalInputs(floor_probabilities(club.probs), club.lambda_home, club.lambda_away,
                          club.home_history, club.away_history, club.elo_diff, source="club")
    features = compute_pre_match_features(db, match)
    X = [[features[col] for col in FEATURE_COLUMNS]]
    proba = models.classifier.predict_proba(X)[0]
    idx = {label: i for i, label in enumerate(models.encoder.classes_)}
    return GoalInputs(
        floor_probabilities((float(proba[idx["H"]]), float(proba[idx["D"]]), float(proba[idx["A"]]))),
        max(float(models.goals_home_model.predict(X)[0]), 0.05),
        max(float(models.goals_away_model.predict(X)[0]), 0.05),
        features["_home_history"], features["_away_history"], features["elo_diff"],
        features.get("_n_historical_matches", 0))


def match_context(db: Session, match: Match, models: "TrainedModels") -> MatchContext:
    g = goal_inputs(db, match, models)
    return MatchContext(
        lambda_home=g.lambda_home, lambda_away=g.lambda_away,
        home_history=g.home_history, away_history=g.away_history,
        classifier=dict(zip(("HOME", "DRAW", "AWAY"), g.probs)),
    )


class TrainedModels:
    def __init__(self, model_dir: str, model_version: str):
        self.classifier = joblib.load(f"{model_dir}/classifier_{model_version}.joblib")
        self.encoder = joblib.load(f"{model_dir}/label_encoder_{model_version}.joblib")
        self.goals_home_model = joblib.load(f"{model_dir}/goals_home_{model_version}.joblib")
        self.goals_away_model = joblib.load(f"{model_dir}/goals_away_{model_version}.joblib")
        # Goles y ganador de las ligas con histórico completo; sin el archivo del
        # modelo entrenado, `available` es False y todo sigue con el v1.
        self.club: ClubModel | None = ClubModel()
        # Córners, tiros, tiros a puerta, tarjetas y faltas no se entrenan:
        # son tasas rodantes + Poisson + calibración sobre el CSV de
        # football-data.co.uk (ver ml/features/count_stats.py).
        self.count_stats = CountStatModels()
        self.colombia_counts = ColombiaCountModels(pd.DataFrame())
        self.count_overlay_loaded = False
        self._overlay_lock = threading.Lock()

    # El complemento del histórico (partidos recientes traídos de la API) cambia
    # cada vez que la liquidación trae estadísticas; el servidor de la API vive
    # días, así que se recarga cada tanto. El job diario es un proceso nuevo.
    COUNT_OVERLAY_MAX_AGE_HOURS = 6

    def ensure_count_overlay(self, db: Session) -> None:
        if self.count_overlay_loaded and self.count_stats.age_hours() < self.COUNT_OVERLAY_MAX_AGE_HOURS:
            return
        with self._overlay_lock:
            if self.count_overlay_loaded and self.count_stats.age_hours() < self.COUNT_OVERLAY_MAX_AGE_HOURS:
                return
            new_count_stats = CountStatModels()
            raw_overlay = load_overlay_raw(db, new_count_stats.resolver)
            new_count_stats.build(raw_overlay)
            colombia_df = load_colombia_frame(db)
            new_colombia = ColombiaCountModels(colombia_df)

            self.count_stats = new_count_stats
            self.colombia_counts = new_colombia
            self.count_overlay_loaded = True
            for key, report in self.count_stats.overlay_report.items():
                state = "en uso" if report.get("used") else f"NO usado: {report.get('reason')}"
                print(f"[histórico] complemento de {key}: {report.get('n', 0)} partidos, {state}")


class ReplayStateCache:
    """Cache en memoria del estado de FeatureReplayer construido sobre el MISMO
    conjunto de partidos (FINISHED, home_goals/away_goals no nulos) y en el MISMO
    orden (kickoff_utc, id) que build_dataset.py.

    Se cachea una vez por día o hasta que cambie el último partido FINISHED.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._replayer: FeatureReplayer | None = None
        self._last_finished_id: int | None = None
        self._last_finished_count: int = 0
        self._built_at: datetime | None = None

    def get_replayer_for_match(self, db: Session, match: Match) -> tuple[FeatureReplayer, int]:
        last_stat = db.execute(
            select(func.max(Match.id), func.count(Match.id)).where(
                Match.status == "FINISHED",
                Match.home_goals.isnot(None),
                Match.away_goals.isnot(None),
            )
        ).one_or_none()
        last_id = last_stat[0] if last_stat else None
        count_finished = last_stat[1] if last_stat else 0

        now = datetime.now(timezone.utc)
        cache_valid = (
            self._replayer is not None
            and self._last_finished_id == last_id
            and self._last_finished_count == count_finished
            and self._built_at is not None
            and (now - self._built_at).total_seconds() < 86400
        )

        with self._lock:
            if not cache_valid:
                replayer = FeatureReplayer()
                matches = db.execute(
                    select(Match)
                    .where(
                        Match.status == "FINISHED",
                        Match.home_goals.isnot(None),
                        Match.away_goals.isnot(None),
                    )
                    .order_by(Match.kickoff_utc, Match.id)
                ).scalars().all()

                for m in matches:
                    rec = MatchRecord(
                        league_id=m.league_id,
                        home_id=m.home_team_id,
                        away_id=m.away_team_id,
                        kickoff=m.kickoff_utc,
                        home_goals=m.home_goals,
                        away_goals=m.away_goals,
                        home_xg=m.home_xg,
                        away_xg=m.away_xg,
                    )
                    replayer.update(rec)

                self._replayer = replayer
                self._last_finished_id = last_id
                self._last_finished_count = count_finished
                self._built_at = now

            # Si el partido evaluado es anterior a partidos ya jugados (ej. en backtesting o histórico),
            # reproducimos únicamente hasta el kickoff de ese partido.
            # Para partidos futuros (SCHEDULED), el estado cacheado completo es el correcto.
            has_future_finished = db.execute(
                select(func.count(Match.id)).where(
                    Match.status == "FINISHED",
                    Match.home_goals.isnot(None),
                    Match.away_goals.isnot(None),
                    Match.kickoff_utc >= match.kickoff_utc,
                )
            ).scalar() or 0

            if has_future_finished == 0:
                return self._replayer, self._last_finished_count
            else:
                hist_replayer = FeatureReplayer()
                past_matches = db.execute(
                    select(Match)
                    .where(
                        Match.status == "FINISHED",
                        Match.home_goals.isnot(None),
                        Match.away_goals.isnot(None),
                        Match.kickoff_utc < match.kickoff_utc,
                    )
                    .order_by(Match.kickoff_utc, Match.id)
                ).scalars().all()
                for m in past_matches:
                    rec = MatchRecord(
                        league_id=m.league_id,
                        home_id=m.home_team_id,
                        away_id=m.away_team_id,
                        kickoff=m.kickoff_utc,
                        home_goals=m.home_goals,
                        away_goals=m.away_goals,
                        home_xg=m.home_xg,
                        away_xg=m.away_xg,
                    )
                    hist_replayer.update(rec)
                return hist_replayer, len(past_matches)


_REPLAY_CACHE = ReplayStateCache()


def compute_pre_match_features(db: Session, match: Match) -> dict:
    """Calcula features pre-partido con la MISMA lógica de FeatureReplayer
    y el MISMO orden (kickoff_utc, id) que build_dataset.py, usando cache de estado.
    """
    replayer, n_historical = _REPLAY_CACHE.get_replayer_for_match(db, match)

    record = MatchRecord(
        league_id=match.league_id,
        home_id=match.home_team_id,
        away_id=match.away_team_id,
        kickoff=match.kickoff_utc,
        home_goals=0,
        away_goals=0,
    )
    feats = replayer.features(record)
    feats["_n_historical_matches"] = n_historical
    return feats


def _market_1x2(db: Session, match: Match) -> tuple[float | None, float | None]:
    """P(local), P(visitante) de las casas sin margen, con la última foto de
    cuotas 1X2 ANTERIOR al inicio. (None, None) si no hay cuotas."""
    from ml.value_betting.market import fair_probabilities

    last = db.execute(
        select(func.max(Odds.recorded_at)).where(
            Odds.match_id == match.id, Odds.market == "1X2", Odds.snapshot_type == "LIVE",
            Odds.recorded_at < match.kickoff_utc,
        )
    ).scalar_one_or_none()
    if last is None:
        return None, None
    by_bookmaker: dict[str, dict[str, float]] = {}
    for o in db.execute(select(Odds).where(
        Odds.match_id == match.id, Odds.market == "1X2", Odds.snapshot_type == "LIVE", Odds.recorded_at == last,
    )).scalars():
        by_bookmaker.setdefault(o.bookmaker, {})[o.selection] = float(o.odds_value)
    fair, _ = fair_probabilities("1X2", by_bookmaker)
    return fair.get("HOME"), fair.get("AWAY")


def predict_match_probabilities(db: Session, match: Match, models: TrainedModels) -> dict[str, float]:
    """Devuelve probabilidades por mercado, con las claves que espera
    jobs/generate_daily_pick.py (ej. '1X2_HOME', 'OU_2.5_OVER', 'BTTS_YES')."""
    goals = goal_inputs(db, match, models)

    # Coherencia matemática global: la matriz de goles se ajusta para que su 1X2
    # coincida exactamente con el del clasificador calibrado (bloques local/empate/visitante),
    # y de ella se derivan conjuntamente 1X2, Doble Oportunidad, Hándicap Asiático, Over/Under y Marcador Exacto.
    goals_market_probs = extended_market_probabilities(
        goals.lambda_home, goals.lambda_away, classifier_1x2=goals.probs
    )

    models.ensure_count_overlay(db)
    if is_colombian(match):
        count_probs = models.colombia_counts.market_probabilities(
            match.home_team.name, match.away_team.name, match.kickoff_utc)
        expected_totals = models.colombia_counts.expected_totals(
            match.home_team.name, match.away_team.name, match.kickoff_utc)
        expected_totals.setdefault("corners", None)
    else:
        country = competition_country(match.league.name, match.league.country) if match.league else None
        market_p_home, market_p_away = _market_1x2(db, match)
        count_probs = models.count_stats.market_probabilities(
            match.home_team.name, match.away_team.name, match.kickoff_utc, country, match.referee,
            market_p_home, market_p_away,
        )
        expected_totals = models.count_stats.expected_totals(
            match.home_team.name, match.away_team.name, match.kickoff_utc, country, match.referee,
            market_p_home, market_p_away,
        )

    return {
        **goals_market_probs,
        **count_probs,
        "_diagnostics": {
            "n_historical_matches": goals.n_historical_matches,
            "home_history": goals.home_history,
            "away_history": goals.away_history,
            "home_elo_diff": goals.elo_diff,
            "goals_model": goals.source,
            "expected_corners": expected_totals["corners"],
            "expected_totals": expected_totals,
        },
    }
