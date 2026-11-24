"""Líneas elegidas por PRECIO (Europa): la casa del usuario paga más de lo justo
según las DEMÁS casas. El modelo no interviene.

Por qué: la regla que de verdad decide los picks de Europa es casi toda precio
(peso del modelo ~0.08), pero el bloqueo por familia medía líneas elegidas por
el modelo solo; con eso tarjetas quedó bloqueada el 7/11, y como solo los picks
gastaban consultas la medición se quedó congelada.

Aquí se guardan con versión propia (settings.price_model_version, no suman al
contador de Europa):
  - familias en TRIAL_FAMILIES (tarjetas): picks A PRUEBA, apuesta chica;
  - las demás: solo se siguen (is_pick_of_day=False), no se apuestan.
Ambas se verifican y toman su cierre. Cuenta una línea por partido y familia, y
solo lo emitido desde el 24/11/2026: el historial que hizo elegir tarjetas
(23 líneas) no sirve para validarlas.
"""
from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Match, Odds, Prediction
from jobs.market_evaluation import _by_bookmaker, reference_probabilities
from ml.value_betting.ev_kelly import evaluate_bet
from ml.value_betting.real_odds_check import (
    MIN_FOR_VALIDATION, MIN_FOR_VERDICT, FamilyCheck, _mean_t, family,
)

TRIAL_FAMILIES = frozenset({"CARDS_OU"})
TRIAL_MAX_STAKE = 0.005      # 0.5 % de la banca como mucho mientras está a prueba
_CACHE_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}


def trial_open(fam: str, checks: dict[str, FamilyCheck]) -> bool:
    """¿La familia sigue a prueba? Hasta 100 líneas, o antes si va claramente mal."""
    if fam not in TRIAL_FAMILIES:
        return False
    c = checks.get(fam)
    return c is None or (c.n < MIN_FOR_VALIDATION and c.verdict != "EN_CONTRA")


def price_lines(match: Match, markets: list[str], odds_for_market: Callable[[str], list[Odds]],
                settings: Settings, now: datetime) -> list[Prediction]:
    """La mejor línea por precio de cada familia en el partido (a lo sumo una)."""
    best: dict[str, Prediction] = {}
    for market in markets:
        rows = odds_for_market(market)
        by_book = _by_bookmaker(rows)
        refs: dict[str, dict[str, float]] = {}
        for o in rows:
            odds = float(o.odds_value)
            if not settings.bookmaker_allowed(o.bookmaker) or not settings.odds_min <= odds <= settings.odds_max:
                continue
            if o.bookmaker not in refs:
                refs[o.bookmaker] = reference_probabilities(market, by_book, o.bookmaker, odds_for_market)
            p = refs[o.bookmaker].get(o.selection)
            if p is None:
                continue
            bet = evaluate_bet(p, odds, kelly_multiplier=settings.kelly_multiplier, max_stake_fraction=TRIAL_MAX_STAKE)
            if not settings.min_pick_ev <= bet.expected_value <= settings.max_plausible_ev:
                continue
            fam = family(market)
            if fam in best and float(best[fam].expected_value) >= bet.expected_value:
                continue
            best[fam] = Prediction(
                match_id=match.id, model_version=settings.price_model_version, market=market, selection=o.selection,
                model_probability=p, bookmaker=o.bookmaker, bookmaker_odds=odds,
                implied_probability=bet.implied_probability, expected_value=bet.expected_value,
                kelly_fraction=bet.kelly_fraction, is_pick_of_day=False, generated_at=now)
    return list(best.values())


def one_per_match_family(preds: list[Prediction]) -> list[Prediction]:
    """Una por partido y familia (líneas del mismo partido se mueven juntas);
    si una se emitió como pick, cuenta esa."""
    out: dict[tuple[int, str], Prediction] = {}
    for p in sorted(preds, key=lambda p: (not p.is_pick_of_day, p.id or 0)):
        out.setdefault((p.match_id, family(p.market)), p)
    return list(out.values())


def closing_prices(db: Session, preds: list[Prediction]) -> dict[int, float]:
    """{id del pick: probabilidad justa del cierre según las DEMÁS casas}."""
    by: dict[tuple[int, str], list[Odds]] = defaultdict(list)
    ids = {p.match_id for p in preds}
    if ids:
        for o in db.execute(select(Odds).where(Odds.match_id.in_(ids), Odds.snapshot_type == "CLOSING")).scalars():
            by[(o.match_id, o.market)].append(o)
    out = {}
    for p in preds:
        rows = by.get((p.match_id, p.market), [])
        fair = reference_probabilities(p.market, _by_bookmaker(rows), p.bookmaker,
                                       lambda m, mid=p.match_id: by.get((mid, m), []))
        if p.selection in fair:
            out[p.id] = fair[p.selection]
    return out


def summarize(fam: str, preds: list[Prediction], closing: dict[int, float]) -> FamilyCheck:
    n, won = len(preds), sum(1 for p in preds if p.is_win)
    roi, roi_t = _mean_t([float(p.bookmaker_odds) - 1 if p.is_win else -1.0 for p in preds])
    clvs = [float(p.bookmaker_odds) * closing[p.id] - 1 for p in preds if p.id in closing]
    clv, clv_t = _mean_t(clvs)
    if n < MIN_FOR_VERDICT:
        verdict = "SIN_MUESTRA"
    else:
        t = clv_t if len(clvs) >= MIN_FOR_VERDICT else roi_t
        verdict = "SIN_CERTEZA" if t is None else "A_FAVOR" if t >= 2 else "EN_CONTRA" if t <= -2 else "SIN_CERTEZA"
    return FamilyCheck(family=fam, n=n, won=won, accuracy=won / n if n else None,
                       implied=sum(1 / float(p.bookmaker_odds) for p in preds) / n if n else None,
                       roi=roi, roi_t=roi_t, n_clv=len(clvs), clv=clv, clv_t=clv_t, verdict=verdict)


def price_check(db: Session, settings: Settings, fresh: bool = False) -> dict[str, FamilyCheck]:
    """Resultado por familia de las líneas elegidas por precio ya jugadas."""
    v = settings.price_model_version
    hit = _cache.get(v)
    if hit and not fresh and time.time() - hit[0] < _CACHE_SECONDS:
        return hit[1]
    preds = one_per_match_family(list(db.execute(select(Prediction).where(
        Prediction.model_version == v, Prediction.is_win.isnot(None))).scalars()))
    closing = closing_prices(db, preds)
    groups: dict[str, list[Prediction]] = defaultdict(list)
    for p in preds:
        groups[family(p.market)].append(p)
    out = {fam: summarize(fam, ps, closing) for fam, ps in groups.items()}
    _cache[v] = (time.time(), out)
    return out
