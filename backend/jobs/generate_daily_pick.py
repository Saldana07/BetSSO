"""Job diario: evalúa todos los mercados de los partidos del día y persiste
el TOP N de "picks del día" (mayor EV dentro de cuota 1.50-2.00 y accuracy
histórica mínima). Pensado para ejecutarse vía cron/scheduler (ej.
APScheduler, Celery beat, o un cron job del sistema) una vez al día antes de
la primera jornada.

Flujo:
  1. Carga partidos del día (ya ingeridos por ml/ingestion/fetch_data.py)
  2. Calcula features (Elo, Poisson/xG, forma ponderada) por partido
  3. Genera probabilidades por mercado (modelo calibrado + Poisson)
  4. Cruza contra cuotas actuales -> EV y Kelly fraccional, con la
     probabilidad mezclada con la de la casa según el peso que los resultados
     le dan al modelo (ml/value_betting/blend.py)
  5. Filtra por [odds_min, odds_max] y accuracy histórica del backtest
  6. Marca is_pick_of_day=True en el top N (settings.top_picks_count) por EV,
     tomando como máximo UN candidato por partido (para no llenar el top 5
     con 5 mercados del mismo juego). Los picks ya emitidos de estos partidos
     no se borran ni se cambian (ml/value_betting/picks.py): ocupan su cupo.
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import SessionLocal
from app.models import BacktestResult, MarketEvaluation, Match, Odds, Prediction
from jobs.market_evaluation import evaluate_match
from ml.features.colombia import is_colombian
from ml.features.count_stats import ALL_SPECS
from ml.value_betting.blend import LiveWeights, load_live_weights
from ml.value_betting.confidence import MIN_BACKTEST_BETS, SkillEvidence
from ml.value_betting.extra_lines import choose as choose_extra, extra_lines
from ml.value_betting.mixed_lines import mixed_lines
from ml.value_betting.picks import merge_with_issued
from ml.value_betting.price_lines import TRIAL_FAMILIES, price_check, price_lines, trial_open
from ml.value_betting.real_odds_check import family

settings = get_settings()

# Mercados que el job evalúa. Solo los que tengan backtest_results con
# habilidad > 0 producen picks; el resto se evalúa pero queda SIN_VALIDAR.
MARKETS = ["1X2", "DOUBLE_CHANCE", "OU_1.5", "OU_2.5", "BTTS"] + [
    spec.market(line) for spec in ALL_SPECS for line in spec.lines
]


def value_bet_evidence(rows: list[tuple[bool, float, float]], s=None) -> SkillEvidence | None:
    """Habilidad con cuotas REALES: de las evaluaciones liquidadas de un mercado
    (gano?, cuota, EV del modelo), solo las que el modelo habría apostado (EV
    y cuota dentro de los límites de un pick). Habilidad = acierto - probabilidad
    que pagaba la cuota: positiva si sus apuestas de valor ganan más de lo que
    el precio supone. None con menos de MIN_BACKTEST_BETS apuestas.

    Antes se usaban TODAS las evaluaciones del mercado, los dos lados (más de y
    menos de): el acierto salía siempre 50% (33% en 1X2) y la "habilidad" era
    menos el margen de la casa en todos los mercados. Eso bloqueó todos los
    picks de Colombia desde el 27/10 y las tarjetas validadas de Europa."""
    s = s or settings
    bets = [(won, odds) for won, odds, ev in rows
            if s.odds_min <= odds <= s.odds_max and s.min_pick_ev <= ev <= s.max_plausible_ev]
    if len(bets) < MIN_BACKTEST_BETS:
        return None
    n = len(bets)
    return SkillEvidence(
        accuracy=round(sum(1 for won, _ in bets if won) / n, 4),
        base_accuracy=round(sum(1.0 / odds for _, odds in bets) / n, 4),
        n_bets=n,
        is_simulated=False,
    )


def _skill_evidence(db: Session, market: str, model_version: str | None = None) -> SkillEvidence:
    """Evidencia de habilidad del modelo en este mercado.
    Europa, antes que nada: el resultado de las líneas elegidas por precio.
    0. Con cuotas reales por FAMILIA (todas las líneas juntas, ver
       ml/value_betting/real_odds_check.py): con MIN_BACKTEST_BETS apuestas de
       valor manda eso; con menos, si ya sale claramente en contra (t <= -2),
       se bloquea (queda SIN_VALIDAR por muestra).
    1. Con cuotas reales, si el modelo ya tiene MIN_BACKTEST_BETS apuestas de
       valor liquidadas en ese mercado (value_bet_evidence).
    2. Si no, la validación del backtest (backtest_results). Lo que solo tenga
       backtest simulado de 538 queda is_simulated=True (y por ende SIN_VALIDAR).
    """
    ver = model_version or settings.model_version
    from ml.value_betting.real_odds_check import MIN_FOR_VALIDATION, check
    if ver == settings.model_version:
        # Europa: manda lo que de verdad se apuesta (líneas elegidas por precio,
        # ml/value_betting/price_lines.py), no lo que habría elegido el modelo.
        price = price_check(db, settings).get(family(market))
        if price is not None and (price.n >= MIN_FOR_VALIDATION or price.verdict == "EN_CONTRA"):
            accuracy, implied = round(price.accuracy, 4), round(price.implied, 4)
            if price.verdict == "EN_CONTRA":     # el cierre dice que no, aunque el resultado vaya bien
                accuracy = min(accuracy, round(implied - 0.0001, 4))
            return SkillEvidence(accuracy=accuracy, base_accuracy=implied, n_bets=price.n, is_simulated=False)
        if family(market) in TRIAL_FAMILIES:     # a prueba: no sale por la vía normal
            return SkillEvidence(None, None, None, is_simulated=False)
    fam = check(db, ver, settings).get(family(market))
    if fam is not None and fam.n >= MIN_FOR_VALIDATION:
        return SkillEvidence(accuracy=round(fam.accuracy, 4), base_accuracy=round(fam.implied, 4),
                             n_bets=fam.n, is_simulated=False)
    if fam is not None and fam.verdict == "EN_CONTRA":
        return SkillEvidence(accuracy=round(fam.accuracy, 4), base_accuracy=round(fam.implied, 4),
                             n_bets=fam.n, is_simulated=False)
    settled = db.execute(
        select(MarketEvaluation.is_win, MarketEvaluation.best_odds, MarketEvaluation.expected_value)
        .where(
            MarketEvaluation.model_version == ver,
            MarketEvaluation.market == market,
            MarketEvaluation.is_win.isnot(None),
            MarketEvaluation.best_odds > 1.0,
        )
    ).all()
    real = value_bet_evidence([(bool(w), float(o), float(ev)) for w, o, ev in settled])
    if real is not None:
        return real

    # 2. Busca en backtest_results
    row = db.execute(
        select(BacktestResult)
        .where(
            BacktestResult.model_version == ver,
            BacktestResult.market == market,
        )
        .order_by(BacktestResult.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if row is None:
        return SkillEvidence(None, None, None, is_simulated=False)

    is_538_sim = (row.season_start == "2016" and row.season_end == "2023") or "sim" in row.season_start.lower()
    return SkillEvidence(
        accuracy=float(row.accuracy) if row.accuracy is not None else None,
        base_accuracy=float(row.base_accuracy) if row.base_accuracy is not None else None,
        n_bets=row.n_bets,
        is_simulated=is_538_sim,
    )


def _day_bounds(day: date | None = None, tz: str | None = None) -> tuple[datetime, datetime]:
    """[inicio, fin) del día pedido, en la zona horaria del usuario/sistema.
    La BD guarda kickoffs en UTC; calcula los límites locales y los convierte a UTC.
    """
    try:
        zone = ZoneInfo(tz) if tz else timezone.utc
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    if day is None:
        day = datetime.now(zone).date()
    start = datetime(day.year, day.month, day.day, tzinfo=zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


def _todays_matches(db: Session, day: date | None = None) -> list[Match]:
    """Partidos SCHEDULED del día en la zona horaria local (America/Bogota).
    Evita que los partidos de las 19:00 en adelante salten al día UTC siguiente.
    """
    now = datetime.now(timezone.utc)
    today_start, today_end = _day_bounds(day, tz=settings.local_timezone)
    stmt = select(Match).where(
        Match.kickoff_utc >= today_start,
        Match.kickoff_utc < today_end,
        Match.status == "SCHEDULED",
        Match.kickoff_utc > now,
    )
    return list(db.execute(stmt).scalars().all())


def _latest_odds(db: Session, match_id: int, market: str) -> list[Odds]:
    """Devuelve SOLO las cuotas del snapshot más reciente de ese mercado.

    Antes esto devolvía todos los snapshots históricos y el job se quedaba con
    la cuota más alta entre todos ellos — es decir, podía calcular el EV sobre
    un precio de hace horas que el mercado ya movió y que nadie puede tomar.
    Las cuotas son perecederas: solo vale la foto más reciente.
    """
    latest_recorded_at = db.execute(
        select(func.max(Odds.recorded_at)).where(
            Odds.match_id == match_id,
            Odds.market == market,
            Odds.snapshot_type == "LIVE",
        )
    ).scalar_one_or_none()

    if latest_recorded_at is None:
        return []

    # Cuotas demasiado viejas tampoco sirven: el mercado ya se movió.
    age_hours = (datetime.now(timezone.utc) - latest_recorded_at).total_seconds() / 3600
    if age_hours > settings.max_odds_age_hours:
        return []

    stmt = select(Odds).where(
        Odds.match_id == match_id,
        Odds.market == market,
        Odds.snapshot_type == "LIVE",
        Odds.recorded_at == latest_recorded_at,
    )
    return list(db.execute(stmt).scalars().all())


def _has_fresh_odds(db: Session, match_id: int) -> bool:
    latest = db.execute(select(func.max(Odds.recorded_at)).where(
        Odds.match_id == match_id, Odds.snapshot_type == "LIVE")).scalar_one_or_none()
    return latest is not None and (datetime.now(timezone.utc) - latest).total_seconds() / 3600 <= settings.max_odds_age_hours


def describe_weights(w: LiveWeights) -> str:
    """"peso del modelo 0.36 (57 partidos, t = 1.0); 1X2: 0 (la casa predice mejor)"."""
    p = w.pooled
    if w.model_only:
        return "el modelo tal cual (sección de prueba: su contador mide al modelo, sin mezclar con la casa)"
    head = (f"peso del modelo sobre la casa {w.default:.2f} "
            + ("(prestado de Europa: sin muestra propia)" if w.borrowed
               else f"({p.n_matches} partidos liquidados, t = {p.t:.1f})" if p.t is not None
               else f"({p.n_matches} partidos liquidados)"))
    notes = [f"{fam}: {w.by_family[fam]:.2f} ({'la casa predice mejor' if src == 'casa' else 'medido aparte'})"
             for fam, src in sorted(w.source.items()) if src != "conjunto"]
    return head + ("; " + "; ".join(notes) if notes else "")


def _pick_key(p: Prediction) -> tuple:
    return p.match_id, p.model_version, p.market, p.selection


def run(model_probabilities_fn, day: date | None = None, scope: str | None = None):
    """model_probabilities_fn(match) -> dict[market_selection] = probability

    Se inyecta como parámetro para desacoplar el job de la implementación
    concreta del modelo (features + XGBoost/Poisson); ver ml/features y
    ml/training para la construcción real de ese callable en producción.
    """
    db = SessionLocal()
    try:
        matches = _todays_matches(db, day)
        # scope="colombia": solo el apartado colombiano (p. ej. para traer las
        # cuotas de un partido de la noche sin tocar los picks de Europa).
        if scope == "colombia":
            matches = [m for m in matches if is_colombian(m)]
        elif scope == "europa":
            matches = [m for m in matches if not is_colombian(m)]
        # Solo se rehacen los partidos con cuotas frescas: sin ellas no se puede
        # evaluar nada, y borrar lo anterior dejaba el partido "sin analizar"
        # (pasó el 30/10 al regenerar por la tarde con las cuotas de la mañana).
        stale = [m for m in matches if not _has_fresh_odds(db, m.id)]
        if stale:
            print(f"{len(stale)} partidos sin cuotas frescas (más de {settings.max_odds_age_hours:g} h): "
                  "se dejan como estaban.")
        matches = [m for m in matches if m not in stale]

        # Idempotencia: si el job se corre más de una vez el mismo día (ej.
        # las cuotas se movieron y se quiere recalcular), se rehacen las
        # evaluaciones y los candidatos de estos partidos. Los picks ya
        # emitidos NO: pudieron haberse apostado y el contador los necesita
        # tal cual se emitieron (ver ml/value_betting/picks.py).
        match_ids = [m.id for m in matches]
        versions = [settings.model_version, settings.colombia_model_version, settings.price_model_version,
                    settings.mixed_model_version, settings.extra_model_version]
        issued = db.execute(select(Prediction).where(
            Prediction.match_id.in_(match_ids), Prediction.model_version.in_(versions),
            Prediction.is_pick_of_day.is_(True))).scalars().all() if match_ids else []
        if match_ids:
            db.execute(Prediction.__table__.delete().where(
                Prediction.match_id.in_(match_ids), Prediction.model_version.in_(versions),
                Prediction.is_pick_of_day.is_(False)))
            db.execute(MarketEvaluation.__table__.delete().where(
                MarketEvaluation.match_id.in_(match_ids), MarketEvaluation.model_version.in_(versions)))

        # Dos apartados que no se mezclan: Europa (modelo validado) y Colombia
        # (modelo propio, picks experimentales con contador aparte).
        candidates: list[Prediction] = []
        colombia_candidates: list[Prediction] = []
        by_price: list[Prediction] = []
        mixed: list[Prediction] = []
        extra: list[Prediction] = []
        n_evaluations = 0
        evidence_cache: dict[tuple[str, str], SkillEvidence] = {}

        def evidence_for(market: str, version: str) -> SkillEvidence:
            if (version, market) not in evidence_cache:
                evidence_cache[(version, market)] = _skill_evidence(db, market, version)
            return evidence_cache[(version, market)]

        skipped_no_history = 0
        weights = {v: load_live_weights(db, settings, v) for v in (settings.model_version, settings.colombia_model_version)}
        for label, v in (("Europa", settings.model_version), ("Colombia", settings.colombia_model_version)):
            print(f"{label}: {describe_weights(weights[v])}")

        for match in matches:
            probabilities = model_probabilities_fn(match)

            # Guarda de suficiencia de datos: sin historial propio de AMBOS
            # equipos, el modelo solo puede devolver la tasa base de la
            # población, y cualquier discrepancia con el mercado se vería
            # como "+EV" cuando en realidad es ignorancia. Ver README.
            diagnostics = probabilities.get("_diagnostics", {})
            history = min(diagnostics.get("home_history", 0), diagnostics.get("away_history", 0))
            if history < settings.min_team_history_matches:
                skipped_no_history += 1
                continue

            # Todos los mercados con cuota quedan guardados como evaluación
            # (para medir el modelo contra la casa); los que pasan el filtro
            # estricto son candidatos a pick. Ver jobs/market_evaluation.py.
            colombian = is_colombian(match)
            version = settings.colombia_model_version if colombian else settings.model_version
            result = evaluate_match(
                match, probabilities, MARKETS,
                odds_for_market=lambda market, match_id=match.id: _latest_odds(db, match_id, market),
                evidence_for_market=lambda market, v=version: evidence_for(market, v),
                settings=settings,
                now=datetime.now(timezone.utc),
                model_version=version,
                # Colombia aún no tiene backtest propio: sus picks son
                # experimentales y su contador aparte es la validación.
                require_validation=not colombian,
                weight_for_market=weights[version].weight,
            )
            db.add_all(result.evaluations)
            n_evaluations += len(result.evaluations)
            if not colombian:
                mixed += mixed_lines(result.evaluations, settings, datetime.now(timezone.utc))
                extra += extra_lines(result.evaluations, settings, datetime.now(timezone.utc))
                by_price += price_lines(match, MARKETS, lambda market, match_id=match.id: _latest_odds(db, match_id, market),
                                        settings, datetime.now(timezone.utc))
            (colombia_candidates if colombian else candidates).extend(result.candidates)

        for label, pool, n, version in (
            ("Europa", candidates, settings.top_picks_count, settings.model_version),
            ("Colombia (experimental)", colombia_candidates, settings.colombia_top_picks_count, settings.colombia_model_version),
        ):
            kept = [p for p in issued if p.model_version == version]
            to_store, top_picks = merge_with_issued(pool, kept, n, _pick_key, lambda p: [p.match_id])
            db.add_all(to_store)
            if kept:
                print(f"{label}: {len(kept)} picks ya emitidos se mantienen tal cual:")
                for p in kept:
                    print(f"  = match={p.match_id} {p.market}/{p.selection} odds={p.bookmaker_odds} EV={p.expected_value:.3f}")
            if not top_picks:
                print(f"{label}: no se encontraron candidatos nuevos que cumplan los criterios hoy.")
                continue
            print(f"{label}: {len(top_picks)} picks nuevos:")
            for i, p in enumerate(top_picks, 1):
                print(f"  {i}. match={p.match_id} {p.market}/{p.selection} odds={p.bookmaker_odds} EV={p.expected_value:.3f}")

        # Líneas por precio: tarjetas a prueba (contador propio) y las demás solo
        # en seguimiento. Una por partido y familia; lo emitido se mantiene.
        kept = [p for p in issued if p.model_version == settings.price_model_version]
        taken = {(p.match_id, family(p.market)) for p in kept}
        by_price = [p for p in by_price if (p.match_id, family(p.market)) not in taken]
        checks = price_check(db, settings)
        trial = [p for p in by_price if trial_open(family(p.market), checks)]
        # El tope es por día de partido; si hay más, quedan en seguimiento.
        _, top = merge_with_issued(trial, kept, settings.price_trial_picks_count, _pick_key, lambda p: [p.match_id])
        db.add_all(by_price)
        print(f"Europa por precio: {len(kept)} a prueba ya emitidas, {len(top)} nuevas y "
              f"{len(by_price) - len(top)} en seguimiento (no se apuestan).")
        for p in top:
            print(f"  a prueba: match={p.match_id} {p.market}/{p.selection} odds={p.bookmaker_odds} EV={p.expected_value:.3f}")

        # Mixtos: modelo y casa lo ven muy probable. Solo en partidos sin otro pick.
        kept_mixed = [p for p in issued if p.model_version == settings.mixed_model_version]
        busy = {p.match_id for p in [*issued, *candidates, *by_price] if p.is_pick_of_day}
        pool = sorted((p for p in mixed if p.match_id not in busy), key=lambda p: -float(p.model_probability))
        chosen = pool[:max(0, settings.mixed_picks_count - len(kept_mixed))]
        for p in chosen:
            p.is_pick_of_day = True
        db.add_all(chosen)
        print(f"Europa, muy probables (modelo + casa): {len(kept_mixed)} ya emitidas y {len(chosen)} nuevas de {len(mixed)}.")
        for p in chosen:
            print(f"  match={p.match_id} {p.market}/{p.selection} odds={p.bookmaker_odds} p={float(p.model_probability):.3f}")

        # Goles, córners y faltas a prueba (sin ventaja comprobada): sección y contador propios.
        kept_extra = [p for p in issued if p.model_version == settings.extra_model_version]
        chosen = choose_extra(extra, kept_extra, settings.extra_per_family)
        for p in chosen:
            p.is_pick_of_day = True
        db.add_all(chosen)
        print(f"Europa, goles/córners/faltas a prueba: {len(kept_extra)} ya emitidas y {len(chosen)} nuevas.")
        for p in chosen:
            print(f"  match={p.match_id} {p.market}/{p.selection} odds={p.bookmaker_odds} p={float(p.model_probability):.3f}")

        print(f"{n_evaluations} mercados evaluados y guardados (para medir el modelo contra la casa).")

        if skipped_no_history:
            print(
                f"\n{skipped_no_history} partidos descartados por historial insuficiente "
                f"(<{settings.min_team_history_matches} partidos por equipo). "
                "Sin historial el modelo solo repite la tasa base y todo parece +EV."
            )

        db.commit()
    finally:
        db.close()


def generate(days: list[date | None], scope: str | None = None) -> None:
    """Genera los picks de varios días cargando los modelos una sola vez."""
    from ml.serving.predict import DEFAULT_MODEL_DIR, TrainedModels, predict_match_probabilities

    models = TrainedModels(model_dir=DEFAULT_MODEL_DIR, model_version=settings.model_version)

    # Una sola sesión para todas las predicciones (antes se abría una
    # conexión nueva por partido).
    prediction_db = SessionLocal()

    def model_probabilities_fn(match: Match) -> dict:
        return predict_match_probabilities(prediction_db, match, models)

    try:
        for day in days:
            run(model_probabilities_fn, day, scope)
    finally:
        prediction_db.close()


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--date", action="append", default=None,
                        help="Día (UTC) a generar, YYYY-MM-DD (se puede repetir). Por defecto hoy.")
    parser.add_argument("--scope", choices=["europa", "colombia"], default=None,
                        help="Solo un apartado; por defecto ambos.")
    args = parser.parse_args()
    generate([date.fromisoformat(d) for d in args.date] if args.date else [None], args.scope)


if __name__ == "__main__":
    main()
