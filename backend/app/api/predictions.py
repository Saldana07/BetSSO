from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import get_db
from app.models import Match, Prediction
from app.models import BacktestResult, League, MarketEvaluation, Odds
from app.schemas import (
    LikelyOption,
    ModelView,
    likely_frontier,
    ColombiaStatus,
    DailyCandidateResponse,
    MarketRow,
    MatchAnalysisSummary,
    MatchMarketsResponse,
    MatchSummary,
    ModelVsMarketFamily,
    ModelVsMarketResponse,
    ModelWeight,
    OutcomeProbs,
    PerformanceResponse,
    PickOfTheDayResponse,
    SimulationResponse,
    ValueCandidate,
)
from ml.serving.predict import get_models, match_context, predict_match_probabilities
from ml.value_betting.ev_kelly import expected_value as ev_of
from ml.simulation.monte_carlo import compare_with, simulate_match
from ml.value_betting.confidence import SkillEvidence, confidence_label
from ml.value_betting.ev_kelly import closing_line_value
from ml.features.colombia import is_colombian
from ml.value_betting.blend import load_live_weights
from ml.value_betting.model_vs_market import EvaluationRow, compare, market_family
from ml.value_betting.settlement import COUNT_MARKET_STATS

router = APIRouter(prefix="/api/predictions", tags=["predictions"])

ConfidenceLevel = Literal["ALTA", "MEDIA", "BAJA"]
_CONFIDENCE_RANK = {"BAJA": 0, "MEDIA": 1, "ALTA": 2}


def _day_bounds(day: date | None = None, tz: str | None = None):
    """[inicio, fin) del día pedido, en la zona horaria del usuario.

    La BD guarda kickoffs en UTC, pero "hoy" para alguien en Colombia a las
    9 de la noche del domingo NO es el lunes UTC que ya empezó: sin esto la
    app mostraba vacío el "Hoy" y mandaba los picks del domingo a "Ayer".
    El frontend manda su zona IANA (America/Bogota); sin `tz`, UTC."""
    try:
        zone = ZoneInfo(tz) if tz else timezone.utc
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    if day is None:
        day = datetime.now(zone).date()
    start = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


Scope = Literal["europa", "colombia"]
# Dos apartados con contadores separados: el fútbol colombiano tiene su propio
# modelo y su propia versión (settings.colombia_model_version).
_SCOPE_QUERY = Query(default="europa", description="europa (modelo validado) o colombia (apartado aparte).")


def _version(scope: str, settings: Settings) -> str:
    return settings.colombia_model_version if scope == "colombia" else settings.model_version


def _price_versions(settings: Settings) -> tuple[str, ...]:
    return (settings.price_model_version, *settings.price_previous_versions)


def _probable_versions(settings: Settings) -> tuple[str, ...]:
    return (settings.mixed_model_version, *settings.mixed_previous_versions)


def _shown(scope: str, settings: Settings):
    """Lo que se MUESTRA como pick: los del apartado y, en Europa, también los
    elegidos por precio y los muy probables, con su etiqueta. Los contadores
    siguen usando _version: lo a prueba se cuenta aparte."""
    own = Prediction.model_version == _version(scope, settings)
    if scope != "europa":
        return own
    return or_(own, and_(
        Prediction.model_version.in_([*_price_versions(settings), *_probable_versions(settings)]),
        Prediction.bookmaker_odds >= settings.odds_min,   # el 24/11 salieron cuatro por debajo, por error
        Prediction.is_pick_of_day.is_(True)))


_DAY_QUERY = Query(default=None, description="Día a consultar (YYYY-MM-DD) en la zona `tz`. Por defecto hoy.")
_TZ_QUERY = Query(default=None, description="Zona horaria IANA del usuario, ej. America/Bogota. Por defecto UTC.")


def _actual_stat(market: str, match: Match) -> int | None:
    """Total real de la estadística del mercado de conteo (córners, tiros...)
    si ya está cargado; None para mercados de goles o si aún no llegó."""
    prefix, _, _ = market.rpartition("_")
    stat = COUNT_MARKET_STATS.get(prefix)
    if stat is None:
        return None
    value = match.stat_totals().get(stat)
    return int(value) if value is not None else None


def _to_response(pred: Prediction, cls=PickOfTheDayResponse):
    match = pred.match
    return cls(
        match_id=match.id,
        home_team=match.home_team.name,
        away_team=match.away_team.name,
        league=match.league.name,
        kickoff_utc=match.kickoff_utc,
        market=pred.market,
        selection=pred.selection,
        bookmaker=pred.bookmaker,
        bookmaker_odds=float(pred.bookmaker_odds),
        model_probability=float(pred.model_probability),
        implied_probability=float(pred.implied_probability),
        expected_value=float(pred.expected_value),
        kelly_fraction=float(pred.kelly_fraction) if pred.kelly_fraction is not None else None,
        historical_accuracy=float(pred.historical_accuracy) if pred.historical_accuracy is not None else None,
        historical_skill=float(pred.historical_skill) if pred.historical_skill is not None else None,
        backtest_n_bets=pred.backtest_n_bets,
        min_odds=(
            round((1 + (get_settings().price_min_ev if pred.model_version == get_settings().price_model_version
                        else get_settings().min_pick_ev)) / float(pred.model_probability), 2)
            if float(pred.model_probability) > 0 and pred.model_version not in _probable_versions(get_settings()) else None
        ),
        is_settled=pred.settled_at is not None,
        is_win=pred.is_win,
        profit_loss=float(pred.profit_loss) if pred.profit_loss is not None else None,
        final_score=(
            f"{match.home_goals}-{match.away_goals}"
            if match.status == "FINISHED" and match.home_goals is not None else None
        ),
        actual_stat=_actual_stat(pred.market, match),
        closing_odds=float(pred.closing_odds) if pred.closing_odds is not None else None,
        confidence_label=confidence_label(
            float(pred.expected_value),
            # Se reconstruye la evidencia desde la foto guardada en el pick:
            # skill = accuracy - base, así que base = accuracy - skill.
            SkillEvidence(
                accuracy=float(pred.historical_accuracy) if pred.historical_accuracy is not None else None,
                base_accuracy=(
                    float(pred.historical_accuracy) - float(pred.historical_skill)
                    if pred.historical_accuracy is not None and pred.historical_skill is not None
                    else None
                ),
                n_bets=pred.backtest_n_bets,
            ),
        ),
        is_pick_of_day=pred.is_pick_of_day,
        trial=pred.model_version in _price_versions(get_settings()),
        probable=pred.model_version in _probable_versions(get_settings()),
    )


@router.get("/top-picks", response_model=list[PickOfTheDayResponse])
def get_top_picks(
    min_confidence: ConfidenceLevel | None = Query(
        default=None, description="Filtra dejando solo picks con esta confianza o mayor (BAJA < MEDIA < ALTA)."
    ),
    day: date | None = _DAY_QUERY,
    tz: str | None = _TZ_QUERY,
    scope: Scope = _SCOPE_QUERY,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Devuelve todas las selecciones elegibles del día, ordenadas por EV
    descendente y con como máximo una selección por partido.

    Lee las selecciones calculadas por el job diario. Si encuentra un pick
    emitido antiguo que ya no pasa los límites actuales, lo reemplaza para
    mostrar por el mejor candidato vigente guardado para ese partido.
    """
    today_start, today_end = _day_bounds(day, tz)

    eligible_candidate = and_(
        Prediction.kelly_fraction.is_not(None),
        Prediction.bookmaker_odds >= settings.odds_min,
        Prediction.bookmaker_odds <= settings.odds_max,
        Prediction.expected_value >= settings.min_pick_ev,
        Prediction.expected_value <= settings.max_plausible_ev,
    )
    stmt = (
        select(Prediction)
        .join(Match, Prediction.match_id == Match.id)
        .where(
            _shown(scope, settings),
            Match.kickoff_utc >= today_start,
            Match.kickoff_utc < today_end,
            or_(
                Prediction.is_pick_of_day.is_(True),
                eligible_candidate,
            ),
        )
        .order_by(Prediction.is_pick_of_day.desc(), Prediction.expected_value.desc())
    )
    stored = db.execute(stmt).scalars().all()
    # Los picks emitidos se conservan en la BD para liquidación e historial.
    # Sin embargo, versiones anteriores podían dejar marcado un pick fuera de
    # cuota/EV. No lo presentamos como recomendación: en ese partido usamos el
    # mejor candidato vigente que ya quedó guardado al generar el día.
    eligible = [
        p for p in stored
        if p.model_version in (*_probable_versions(settings), settings.price_model_version)   # ya pasaron su propia regla
        and float(p.bookmaker_odds) >= settings.odds_min
        or p.kelly_fraction is not None
        and settings.odds_min <= float(p.bookmaker_odds) <= settings.odds_max
        and settings.min_pick_ev <= float(p.expected_value) <= settings.max_plausible_ev
    ]
    by_match: dict[tuple[int, str], Prediction] = {}
    for p in eligible:
        key = (p.match_id, p.model_version)
        current = by_match.get(key)
        if current is None or float(p.expected_value) > float(current.expected_value):
            by_match[key] = p
        elif float(p.expected_value) == float(current.expected_value) and p.is_pick_of_day:
            by_match[key] = p
    # Con ventaja primero; los muy probables después.
    picks = sorted(by_match.values(),
                   key=lambda p: (p.model_version in _probable_versions(settings), -float(p.expected_value)))
    responses = [_to_response(p) for p in picks]

    if min_confidence is not None:
        min_rank = _CONFIDENCE_RANK[min_confidence]
        responses = [r for r in responses if _CONFIDENCE_RANK[r.confidence_label] >= min_rank]

    if not responses:
        when = "hoy" if day is None else f"el {day.isoformat()}"
        detail = (
            f"No hay picks con confianza {min_confidence} o mayor {when}."
            if min_confidence
            else f"No hay ninguna apuesta segura {when} que cumpla los criterios (cuota 1.50-2.00, +EV)."
        )
        raise HTTPException(status_code=404, detail=detail)

    return responses


def _best_1x2_odds(db: Session, match_id: int, settings: Settings) -> dict[str, float] | None:
    """Mejor cuota por selección del snapshot 1X2 más reciente (y no vencido)."""
    latest = db.execute(
        select(func.max(Odds.recorded_at)).where(
            Odds.match_id == match_id, Odds.market == "1X2", Odds.snapshot_type == "LIVE"
        )
    ).scalar_one_or_none()
    if latest is None:
        return None
    if (datetime.now(timezone.utc) - latest).total_seconds() / 3600 > settings.max_odds_age_hours:
        return None

    rows = db.execute(
        select(Odds.selection, func.max(Odds.odds_value))
        .where(Odds.match_id == match_id, Odds.market == "1X2", Odds.recorded_at == latest)
        .group_by(Odds.selection)
    ).all()
    odds = {selection: float(value) for selection, value in rows}
    return odds if {"HOME", "DRAW", "AWAY"} <= odds.keys() else None


@router.get("/{match_id}/simulation", response_model=SimulationResponse)
def get_simulation(
    match_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """10,000 simulaciones de Montecarlo del partido con incertidumbre sobre la
    fuerza de los equipos, comparadas con el clasificador y con el mercado.

    La semilla es el match_id: el resultado es reproducible entre recargas
    (si no, los % bailarían ±0.5% cada vez y parecería que algo cambió).
    """
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")

    ctx = match_context(db, match, get_models(model_version=settings.model_version))
    sim = simulate_match(
        ctx.lambda_home, ctx.lambda_away, ctx.home_history, ctx.away_history, seed=match_id
    )
    comparison = compare_with(sim, ctx.classifier, _best_1x2_odds(db, match_id, settings))

    return SimulationResponse(
        match_id=match.id,
        home_team=match.home_team.name,
        away_team=match.away_team.name,
        n_simulations=sim.n_simulations,
        home_history=ctx.home_history,
        away_history=ctx.away_history,
        expected_home_goals=sim.expected_home_goals,
        expected_away_goals=sim.expected_away_goals,
        monte_carlo=OutcomeProbs(**comparison.monte_carlo),
        ci_home=sim.ci_home,
        ci_draw=sim.ci_draw,
        ci_away=sim.ci_away,
        total_goals_distribution=sim.total_goals_distribution,
        top_scorelines=sim.top_scorelines,
        p_over_2_5=sim.p_over_2_5,
        p_btts=sim.p_btts,
        classifier=OutcomeProbs(**comparison.classifier),
        market_fair=OutcomeProbs(**comparison.market_fair) if comparison.market_fair else None,
        model_disagreement=comparison.model_disagreement,
        value_candidates=[ValueCandidate(**c) for c in comparison.value_candidates],
        conclusion=comparison.conclusion,
    )



@router.get("/matches/today", response_model=list[MatchSummary])
def get_todays_matches(day: date | None = _DAY_QUERY, tz: str | None = _TZ_QUERY, scope: Scope = _SCOPE_QUERY,
                       db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    """Partidos del día (hoy por defecto) que tienen cuotas sincronizadas —
    es decir, los que pasaron el filtro de historial suficiente (sync_odds
    solo pide cuotas de esos). Son los partidos que se pueden analizar
    mercado a mercado, haya o no picks estrictos."""
    start, end = _day_bounds(day, tz)
    rows = db.execute(
        select(
            Match,
            func.count(func.distinct(Odds.market + "/" + Odds.selection)).label("n_markets"),
        )
        .join(Odds, Odds.match_id == Match.id)
        .where(Match.kickoff_utc >= start, Match.kickoff_utc < end, Odds.snapshot_type == "LIVE")
        .group_by(Match.id)
        .order_by(Match.kickoff_utc)
    ).all()

    eligible_cond = and_(
        Prediction.kelly_fraction.is_not(None),
        Prediction.bookmaker_odds >= settings.odds_min,
        Prediction.bookmaker_odds <= settings.odds_max,
        Prediction.expected_value >= settings.min_pick_ev,
        Prediction.expected_value <= settings.max_plausible_ev,
    )
    picked = set(
        db.execute(
            select(Prediction.match_id)
            .join(Match, Prediction.match_id == Match.id)
            .where(
                Match.kickoff_utc >= start, Match.kickoff_utc < end,
                _shown(scope, settings),
                or_(Prediction.is_pick_of_day.is_(True), eligible_cond),
            )
        ).scalars().all()
    )
    rows = [(m, n) for m, n in rows if is_colombian(m) == (scope == "colombia")]
    match_ids = [m.id for m, _ in rows]
    version = _version(scope, settings)

    preds_stmt = (
        select(Prediction)
        .where(Prediction.match_id.in_(match_ids), _shown(scope, settings))
        .order_by(Prediction.is_pick_of_day.desc(), Prediction.expected_value.desc())
    )
    preds = db.execute(preds_stmt).scalars().all() if match_ids else []
    top_pred_by_match: dict[int, Prediction] = {}
    for p in preds:
        top_pred_by_match.setdefault(p.match_id, p)

    evaluations_by_key: dict[tuple[int, str, str], MarketEvaluation] = {}
    if match_ids:
        evals = db.execute(
            select(MarketEvaluation)
            .where(MarketEvaluation.match_id.in_(match_ids), MarketEvaluation.model_version == version)
        ).scalars().all()
        for e in evals:
            evaluations_by_key[(e.match_id, e.market, e.selection)] = e
    evals_by_match: dict[int, list[MarketEvaluation]] = {}
    for e in evaluations_by_key.values():
        evals_by_match.setdefault(e.match_id, []).append(e)
    weights = load_live_weights(db, settings, version) if match_ids else None

    evaluated = dict(db.execute(
        select(MarketEvaluation.match_id, func.count(MarketEvaluation.id))
        .where(MarketEvaluation.match_id.in_(match_ids),
               MarketEvaluation.model_version == version)
        .group_by(MarketEvaluation.match_id)
    ).all()) if match_ids else {}
    odds_at = dict(db.execute(
        select(Odds.match_id, func.max(Odds.recorded_at))
        .where(Odds.match_id.in_(match_ids), Odds.snapshot_type == "LIVE").group_by(Odds.match_id)
    ).all()) if match_ids else {}

    def build_analysis(m_id: int) -> MatchAnalysisSummary | None:
        # Si el partido ya tiene un pick emitido o candidato oficial en Prediction,
        # lo usamos directamente para que la tarjeta coincida 100% con los picks recomendados.
        p = top_pred_by_match.get(m_id)
        if p is not None:
            odds_val = float(p.bookmaker_odds)
            skill = float(p.historical_skill) if p.historical_skill is not None else None
            validation = (
                "VALIDADO" if (skill is not None and skill >= settings.min_historical_skill)
                else ("SIN_VENTAJA" if skill is not None else ("VALIDADO" if (scope == "colombia" and p.is_pick_of_day) else "SIN_VALIDAR"))
            )
            is_rec = bool(
                p.is_pick_of_day or (
                    p.kelly_fraction is not None
                    and settings.odds_min <= odds_val <= settings.odds_max
                    and settings.min_pick_ev <= float(p.expected_value) <= settings.max_plausible_ev
                )
            )
            return MatchAnalysisSummary(
                market=p.market,
                selection=p.selection,
                bookmaker=p.bookmaker,
                odds=odds_val,
                model_probability=float(p.model_probability),
                implied_probability=float(p.implied_probability),
                expected_value=float(p.expected_value),
                validation=validation,
                is_recommended=is_rec,
                confidence_label=confidence_label(
                    float(p.expected_value),
                    SkillEvidence(
                        accuracy=float(p.historical_accuracy) if p.historical_accuracy is not None else None,
                        base_accuracy=(
                            float(p.historical_accuracy) - float(p.historical_skill)
                            if p.historical_accuracy is not None and p.historical_skill is not None
                            else None
                        ),
                        n_bets=p.backtest_n_bets,
                    ),
                ),
                is_settled=p.settled_at is not None,
                is_win=p.is_win,
                profit_loss=float(p.profit_loss) if p.profit_loss is not None else None,
            )

        # Sin pick ni candidato: ninguna opción pasó los filtros de pick. Se
        # muestra la mejor del mercado con la MISMA ventaja que deciden los picks
        # (en Europa, mezclada con la casa; en Colombia, la del modelo), marcada
        # como no elegible y con el motivo. Antes salía la ventaja cruda del
        # modelo sobre todos los mercados (incluidos los bloqueados o que ni se
        # evalúan para picks): 105 de 106 tarjetas de Europa del 24-31/10
        # mostraban "+EV" en mercados que el sistema no recomendaría.
        options = []
        for e in evals_by_match.get(m_id, []):
            m_p, odds_val = float(e.model_probability), float(e.best_odds)
            fair = float(e.market_fair_probability) if e.market_fair_probability is not None else None
            w = weights.weight(e.market) if weights else 0.0
            if scope == "colombia":
                p_rule = m_p
            elif fair is not None:
                p_rule = fair + w * (m_p - fair)
            else:
                continue
            ev_rule = p_rule * odds_val - 1
            if not settings.football_bookmaker_ok(e.best_bookmaker):
                reason = "Solo la ofrecen casas que no usas"
            elif not settings.odds_min <= odds_val <= settings.odds_max:
                reason = f"Cuota fuera de {settings.odds_min:.2f}–{settings.odds_max:.2f}"
            elif scope != "colombia" and w <= 0:
                reason = "En este tipo de mercado la casa acierta más que el modelo"
            elif e.validation == "SIN_VENTAJA":
                reason = "El historial de este mercado no muestra ventaja"
            elif e.validation != "VALIDADO":
                reason = "Mercado sin validar todavía"
            elif ev_rule < settings.min_pick_ev:
                reason = f"Ventaja menor al {settings.min_pick_ev * 100:.0f}%"
            elif ev_rule > settings.max_plausible_ev:
                reason = f"Ventaja sospechosa (más del {settings.max_plausible_ev * 100:.0f}%)"
            else:
                reason = "No pasó la revisión final del pick"
            usable = settings.football_bookmaker_ok(e.best_bookmaker) and settings.odds_min <= odds_val <= settings.odds_max
            options.append((usable, ev_rule, p_rule, reason, e))
        if not options:
            return None
        usable, ev_rule, p_rule, reason, e = max(options, key=lambda o: (o[0], o[1]))
        odds_val = float(e.best_odds)
        # La línea más probable según el modelo solo (en tus casas y en el rango
        # de cuota de los picks), para ponerla al lado de la del mercado.
        mine = [x for x in evals_by_match.get(m_id, []) if settings.football_bookmaker_ok(x.best_bookmaker)
                and settings.odds_min <= float(x.best_odds) <= settings.odds_max]
        top = max(mine, key=lambda x: (float(x.model_probability), float(x.best_odds)), default=None)
        model_view = ModelView(
            market=top.market, selection=top.selection, bookmaker=top.best_bookmaker, odds=float(top.best_odds),
            probability=float(top.model_probability),
            expected_value=float(top.model_probability) * float(top.best_odds) - 1, is_win=top.is_win) if top is not None else None
        return MatchAnalysisSummary(
            model_view=model_view,
            market=e.market,
            selection=e.selection,
            bookmaker=e.best_bookmaker,
            odds=odds_val,
            model_probability=p_rule,
            implied_probability=1.0 / odds_val,
            expected_value=ev_rule,
            validation=e.validation or "SIN_VALIDAR",
            is_recommended=False,
            eligible=False,
            reason=reason,
            confidence_label="BAJA",
            is_settled=e.settled_at is not None,
            is_win=e.is_win,
            profit_loss=((odds_val - 1.0) if e.is_win else -1.0) if e.is_win is not None else None,
        )

    def likely_options(m_id: int) -> list[LikelyOption]:
        return likely_frontier([
            LikelyOption(market=e.market, selection=e.selection, bookmaker=e.best_bookmaker, odds=float(e.best_odds),
                         probability=float(e.market_fair_probability), is_win=e.is_win)
            for e in evals_by_match.get(m_id, [])
            if e.market_fair_probability is not None and settings.bookmaker_allowed(e.best_bookmaker)
            ], settings.odds_min, settings.odds_max)

    return [
        MatchSummary(
            match_id=m.id, home_team=m.home_team.name, away_team=m.away_team.name,
            league=m.league.name, kickoff_utc=m.kickoff_utc, n_markets=n, n_evaluated=evaluated.get(m.id, 0),
            has_pick=m.id in picked,
            odds_at=odds_at.get(m.id),
            status=m.status,
            final_score=f"{m.home_goals}-{m.away_goals}" if m.status == "FINISHED" and m.home_goals is not None else None,
            top_analysis=build_analysis(m.id),
            likely=likely_options(m.id),
        )
        for m, n in rows
    ]


@router.get("/{match_id}/markets", response_model=MatchMarketsResponse)
def get_match_markets(
    match_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """TODOS los mercados con cuota de un partido, evaluados por el modelo y
    ordenados por EV: el primero es "lo más favorable". Junto a cada uno va la
    validación del mercado, porque un EV alto en un mercado sin habilidad
    demostrada no es una oportunidad, es el modelo equivocándose.

    Es una vista de ANÁLISIS: muestra todo. Los picks del día siguen siendo el
    filtro estricto (validado, en rango, EV plausible)."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado.")

    version = settings.colombia_model_version if is_colombian(match) else settings.model_version
    probs = predict_match_probabilities(db, match, get_models(model_version=settings.model_version))
    diagnostics = probs.get("_diagnostics", {})

    # Mejor cuota por mercado/selección del snapshot más reciente.
    latest = db.execute(
        select(func.max(Odds.recorded_at)).where(Odds.match_id == match_id, Odds.snapshot_type == "LIVE")
    ).scalar_one_or_none()
    if latest is None:
        raise HTTPException(status_code=404, detail="Este partido no tiene cuotas sincronizadas.")
    odds_rows = db.execute(
        select(Odds).where(Odds.match_id == match_id, Odds.snapshot_type == "LIVE", Odds.recorded_at == latest)
    ).scalars().all()
    # La cuota que el usuario puede tomar: la mejor de SUS casas (Betano, Bwin);
    # otra casa solo si ninguna de las suyas ofrece esa selección. Antes salía
    # la mejor de todas, y una tarjeta mostraba "1.85 en Pinnacle".
    best: dict[tuple[str, str], Odds] = {}
    best_allowed: dict[tuple[str, str], Odds] = {}
    for o in odds_rows:
        key = (o.market, o.selection)
        if key not in best or o.odds_value > best[key].odds_value:
            best[key] = o
        if settings.bookmaker_allowed(o.bookmaker) and (key not in best_allowed or o.odds_value > best_allowed[key].odds_value):
            best_allowed[key] = o
    best.update(best_allowed)

    # Evidencia de habilidad por mercado (fila más reciente de backtest_results).
    evidence: dict[str, BacktestResult] = {}
    version = settings.colombia_model_version if is_colombian(match) else settings.model_version
    for row in db.execute(
        select(BacktestResult).where(BacktestResult.model_version == version)
        .order_by(BacktestResult.created_at.desc())
    ).scalars().all():
        evidence.setdefault(row.market, row)

    picked = {
        (p.market, p.selection)
        for p in db.execute(select(Prediction).where(
            Prediction.match_id == match_id, Prediction.is_pick_of_day.is_(True),
            _shown("colombia" if is_colombian(match) else "europa", settings))).scalars().all()
    }

    rows: list[MarketRow] = []
    for (market, selection), o in best.items():
        p_model = probs.get(f"{market}_{selection}")
        if p_model is None:
            continue
        odds = float(o.odds_value)
        ev = ev_of(p_model, odds)
        ev_row = evidence.get(market)
        skill = None
        if ev_row is not None and ev_row.accuracy is not None and ev_row.base_accuracy is not None:
            skill = float(ev_row.accuracy) - float(ev_row.base_accuracy)
        validation = "SIN_VALIDAR" if skill is None else ("VALIDADO" if skill >= settings.min_historical_skill else "SIN_VENTAJA")
        rows.append(MarketRow(
            market=market, selection=selection, bookmaker=o.bookmaker, odds=odds,
            model_probability=float(p_model), implied_probability=1.0 / odds, expected_value=ev,
            historical_skill=skill, backtest_n_bets=ev_row.n_bets if ev_row else None,
            validation=validation,
            in_odds_range=settings.odds_min <= odds <= settings.odds_max,
            ev_suspicious=ev > settings.max_plausible_ev,
            is_pick=(market, selection) in picked,
        ))

    # "Lo más favorable" no puede ser simplemente el EV más alto: el EV más alto
    # es casi siempre el mayor error del modelo (por eso existe ev_suspicious).
    # Pero tampoco puede ser "lo validado aunque tenga EV negativo": en el
    # ensayo del 17/09 un córners con EV -11.8% salió primero solo por ser el
    # único mercado validado, y encima ganó — suerte disfrazada de acierto.
    # Orden: primero lo que tiene EV real (>= piso de pick), dentro de eso por
    # credibilidad (validado > sin validar > sin ventaja) y luego por EV; los
    # sospechosos al final de su grupo; todo lo sin EV real, al fondo.
    tier = {"VALIDADO": 0, "SIN_VALIDAR": 1, "SIN_VENTAJA": 2}
    # Un EV sospechoso tampoco es favorable: si el flag dice "probablemente error
    # del modelo", no puede ser el titular. Va al fondo con los sin EV real.
    rows.sort(key=lambda r: (r.expected_value < settings.min_pick_ev or r.ev_suspicious, tier[r.validation], -r.expected_value))
    return MatchMarketsResponse(
        match_id=match.id, home_team=match.home_team.name, away_team=match.away_team.name,
        league=match.league.name, kickoff_utc=match.kickoff_utc,
        home_history=diagnostics.get("home_history", 0), away_history=diagnostics.get("away_history", 0),
        rows=rows,
    )


@router.get("/colombia/status", response_model=ColombiaStatus)
def get_colombia_status(db: Session = Depends(get_db)):
    """Progreso del historial colombiano (se completa solo con la cuota gratuita)."""
    import itertools
    from collections import Counter

    from ml.features.colombia import COLOMBIA_DIVISIONS
    from ml.ingestion import import_colombia

    rows = db.execute(
        select(Match.home_team_id, Match.away_team_id, Match.home_corners.isnot(None))
        .join(League, Match.league_id == League.id)
        .where(League.api_league_id.in_(COLOMBIA_DIVISIONS), Match.status == "FINISHED")
    ).all()
    with_stats = Counter()
    teams = set()
    for h, a, has_stats in rows:
        teams |= {h, a}
        if has_stats:
            with_stats[h] += 1
            with_stats[a] += 1
    state = import_colombia._state()
    n_teams = len(import_colombia._current_primera_a_teams(db))
    pairs_total = n_teams * (n_teams - 1) // 2
    seasons_left = len(import_colombia.COLOMBIA_LEAGUES) * len(import_colombia.FREE_PLAN_SEASONS) - len(state["seasons"])
    return ColombiaStatus(
        matches=len(rows),
        matches_with_stats=sum(1 for *_, st in rows if st),
        teams_ready=sum(1 for n in with_stats.values() if n >= 10),
        teams_total=len(teams),
        import_requests_left=max(0, seasons_left) + max(0, pairs_total - len(state["pairs"])),
    )


@router.get("/model-vs-market", response_model=ModelVsMarketResponse)
def get_model_vs_market(scope: Scope = _SCOPE_QUERY, db: Session = Depends(get_db),
                        settings: Settings = Depends(get_settings)):
    """¿El modelo predice mejor que la casa? Compara, sobre TODOS los mercados
    evaluados y liquidados (no solo los picks), el error del modelo con el de
    la probabilidad de las casas sin margen. Es la prueba que el backtest
    contra la tasa base no puede dar. Ver ml/value_betting/model_vs_market.py."""
    version = _version(scope, settings)
    evaluated = db.execute(
        select(func.count(MarketEvaluation.id)).where(MarketEvaluation.model_version == version)
    ).scalar_one()
    settled_rows = db.execute(
        select(MarketEvaluation).where(MarketEvaluation.is_win.isnot(None), MarketEvaluation.model_version == version)
    ).scalars().all()

    comparisons = compare([
        EvaluationRow(e.match_id, e.market, float(e.model_probability), float(e.market_fair_probability), bool(e.is_win))
        for e in settled_rows if e.market_fair_probability is not None
    ])

    value: dict[str, list[float]] = {}
    for e in settled_rows:
        ev, odds = float(e.expected_value), float(e.best_odds)
        if ((e.validation == "VALIDADO" or scope == "colombia") and settings.min_pick_ev <= ev <= settings.max_plausible_ev
                and settings.odds_min <= odds <= settings.odds_max):
            value.setdefault(market_family(e.market), []).append(odds - 1 if e.is_win else -1.0)

    weights = load_live_weights(db, settings, version)
    families = []
    for c in comparisons:
        pnl = value.get(c.family, [])
        families.append(ModelVsMarketFamily(
            family=c.family, n_matches=c.n_matches, n_markets=c.n_markets,
            brier_model=round(c.brier_model, 4), brier_market=round(c.brier_market, 4),
            t_stat=round(c.t_stat, 2) if c.t_stat is not None else None, verdict=c.verdict,
            value_bets=len(pnl), value_bets_won=sum(1 for x in pnl if x > 0), value_bets_pnl=round(sum(pnl), 2),
            weight=round(weights.by_family.get(c.family, weights.default), 2),
            weight_source=weights.source.get(c.family, "conjunto"),
        ))
    p = weights.pooled
    model_weight = ModelWeight(value=round(weights.default, 2), raw=round(p.w, 2),
                               t_stat=round(p.t, 2) if p.t is not None else None, n_matches=p.n_matches,
                               borrowed=weights.borrowed, model_only=weights.model_only)
    return ModelVsMarketResponse(evaluated=evaluated, settled=len(settled_rows), families=families,
                                 model_weight=model_weight)


@router.get("/performance", response_model=PerformanceResponse)
def get_performance(scope: Scope = _SCOPE_QUERY, db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings)):
    """Desempeño REAL de los picks recomendados que ya se liquidaron.

    A diferencia del backtest (que simula el pasado), esto mide lo que de
    verdad pasó con los picks que el sistema emitió. Es la única métrica que
    responde "¿esto gana dinero?". La llena jobs/settle_predictions.py.
    """
    version = _version(scope, settings)
    settled = db.execute(
        select(
            func.count(Prediction.id),
            func.count(Prediction.id).filter(Prediction.is_win.is_(True)),
            func.coalesce(func.sum(Prediction.profit_loss), 0),
        ).where(Prediction.settled_at.isnot(None),
                Prediction.model_version == version)
    ).one()

    total, wins, pnl = settled[0], settled[1], float(settled[2])

    rec_settled = db.execute(
        select(
            func.count(Prediction.id),
            func.count(Prediction.id).filter(Prediction.is_win.is_(True)),
            func.coalesce(func.sum(Prediction.profit_loss), 0),
        ).where(Prediction.is_pick_of_day.is_(True), Prediction.settled_at.isnot(None),
                Prediction.model_version == version)
    ).one()

    rec_total, rec_wins, rec_pnl = rec_settled[0], rec_settled[1], float(rec_settled[2])

    pending = db.execute(
        select(func.count(Prediction.id)).where(
            Prediction.settled_at.is_(None),
            Prediction.model_version == version,
        )
    ).scalar_one()

    clv_rows = db.execute(
        select(Prediction.bookmaker_odds, Prediction.closing_odds).where(
            Prediction.closing_odds.isnot(None),
            Prediction.model_version == version,
        )
    ).all()
    clvs = [closing_line_value(float(taken), float(closing)) for taken, closing in clv_rows]

    return PerformanceResponse(
        clv_picks=len(clvs),
        avg_clv_pct=(sum(clvs) / len(clvs) * 100) if clvs else None,
        positive_clv_rate=(sum(c > 0 for c in clvs) / len(clvs)) if clvs else None,
        settled_picks=total,
        wins=wins,
        losses=total - wins,
        hit_rate=(wins / total) if total else None,
        profit_loss_units=round(pnl, 3),
        # Yield a stake plano de 1 unidad: P&L total / unidades arriesgadas.
        yield_pct=(pnl / total * 100) if total else None,
        pending_picks=pending,
        recommended_settled=rec_total,
        recommended_wins=rec_wins,
        recommended_losses=rec_total - rec_wins,
        recommended_hit_rate=(rec_wins / rec_total) if rec_total else None,
        recommended_profit_loss=round(rec_pnl, 3),
        recommended_yield_pct=(rec_pnl / rec_total * 100) if rec_total else None,
    )


@router.get("/daily-candidates", response_model=list[DailyCandidateResponse])
def get_daily_candidates(
    min_confidence: ConfidenceLevel | None = Query(
        default=None, description="Filtra dejando solo candidatos con esta confianza o mayor (BAJA < MEDIA < ALTA)."
    ),
    day: date | None = _DAY_QUERY,
    tz: str | None = _TZ_QUERY,
    scope: Scope = _SCOPE_QUERY,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Lista TODOS los candidatos del día que pasaron el filtro de cuota/EV
    (incluye los del top-picks), ordenados por EV descendente — útil para
    el frontend mostrar el resto de opciones evaluadas."""
    today_start, today_end = _day_bounds(day, tz)

    stmt = (
        select(Prediction)
        .join(Match, Prediction.match_id == Match.id)
        .where(
            Prediction.model_version == _version(scope, settings),
            Prediction.bookmaker_odds >= settings.odds_min,
            Prediction.bookmaker_odds <= settings.odds_max,
            Prediction.expected_value >= settings.min_pick_ev,
            Prediction.expected_value <= settings.max_plausible_ev,
            Prediction.kelly_fraction.is_not(None),
            Match.kickoff_utc >= today_start,
            Match.kickoff_utc < today_end,
        )
        .order_by(Prediction.expected_value.desc())
    )
    picks = db.execute(stmt).scalars().all()
    responses = [_to_response(p, cls=DailyCandidateResponse) for p in picks]

    if min_confidence is not None:
        min_rank = _CONFIDENCE_RANK[min_confidence]
        responses = [r for r in responses if _CONFIDENCE_RANK[r.confidence_label] >= min_rank]

    return responses
