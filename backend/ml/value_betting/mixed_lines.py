"""Picks MIXTOS de Europa: modelo + casa de acuerdo en que es muy probable,
aunque la cuota no pague de más (pedido del usuario, 24/11/2026).

Medido en 468 partidos (14/9-23/11, Betano/Bwin, una línea por partido):
  - cuota 1.25-1.50, modelo y casa >= 70 %: 153 líneas, 77.1 % acierto, -0.6 %;
  - cuota 1.50-2.00, modelo >= 65 %: 86 líneas, 69.8 % acierto, +13 % (t = 1.6).
Son los mejores cortes de unas 80 pruebas: lo futuro será probablemente peor.
Por eso van con versión y contador propios. "La más probable del modelo" sola,
sin la casa, perdía (-6 a -10 %).
"""
from __future__ import annotations

from datetime import datetime

from app.core.config import Settings
from app.models import MarketEvaluation, Prediction
from ml.value_betting.ev_kelly import evaluate_bet

LIKELY_MIN = 0.70            # cuota 1.25-1.50: los dos por encima
LIKELY_MIN_ODDS = 1.25
STRONG_MODEL_MIN = 0.65      # cuota 1.50-2.00: el modelo por encima de esto y de la casa
MAX_STAKE = 0.005


def is_mixed(model: float, house: float, odds: float, settings: Settings) -> bool:
    if LIKELY_MIN_ODDS <= odds < settings.odds_min:
        return model >= LIKELY_MIN and house >= LIKELY_MIN
    if settings.odds_min <= odds <= settings.odds_max:
        return model >= STRONG_MODEL_MIN and model >= house
    return False


def mixed_lines(evaluations: list[MarketEvaluation], settings: Settings, now: datetime) -> list[Prediction]:
    """La línea mixta más probable del partido (a lo sumo una). La probabilidad
    que se muestra es mitad modelo y mitad casa."""
    best: Prediction | None = None
    for e in evaluations:
        if e.market_fair_probability is None or not settings.bookmaker_allowed(e.best_bookmaker):
            continue
        model, house, odds = float(e.model_probability), float(e.market_fair_probability), float(e.best_odds)
        if not is_mixed(model, house, odds, settings):
            continue
        p = (model + house) / 2
        if best is not None and float(best.model_probability) >= p:
            continue
        bet = evaluate_bet(p, odds, kelly_multiplier=settings.kelly_multiplier, max_stake_fraction=MAX_STAKE)
        best = Prediction(
            match_id=e.match_id, model_version=settings.mixed_model_version, market=e.market, selection=e.selection,
            model_probability=p, bookmaker=e.best_bookmaker, bookmaker_odds=odds,
            implied_probability=bet.implied_probability, expected_value=bet.expected_value,
            kelly_fraction=bet.kelly_fraction, is_pick_of_day=False, generated_at=now)
    return [best] if best is not None else []
