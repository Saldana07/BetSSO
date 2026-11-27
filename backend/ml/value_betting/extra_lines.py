"""Goles, córners y faltas A PRUEBA (pedido del usuario, 27/11/2026).

Medido antes de abrirla (491 partidos, 14/9-26/11, Betano/Bwin, cuota 1.50-2.00,
una línea por partido): ninguna regla le gana a la casa.
  - goles más/menos: entre -4 % y -19 %;
  - córners: entre -1 % y -29 %;
  - faltas: 13 partidos, sin muestra (la API casi no trae faltas desde el 25/10).
Por eso NO son picks: van en su sección, con etiqueta "sin ventaja comprobada",
apuesta mínima y contador propio. Se elige la línea más probable según
modelo y casa (mitad y mitad), sin exigir que pague de más.
"""
from __future__ import annotations

from datetime import datetime

from app.core.config import Settings
from app.models import MarketEvaluation, Prediction
from ml.value_betting.ev_kelly import evaluate_bet
from ml.value_betting.real_odds_check import family

EXTRA_FAMILIES = {"OU": "Goles", "CORNERS_OU": "Córners", "FOULS_OU": "Faltas"}
EXTRA_STAKE = 0.0025        # apuesta mínima: 0.25 % de la banca


def extra_lines(evaluations: list[MarketEvaluation], settings: Settings, now: datetime) -> list[Prediction]:
    """A lo sumo una línea por familia del partido: la más probable entre 1.50 y 2.00."""
    best: dict[str, Prediction] = {}
    for e in evaluations:
        fam = family(e.market)
        if fam not in EXTRA_FAMILIES or e.market_fair_probability is None:
            continue
        if not settings.bookmaker_allowed(e.best_bookmaker):
            continue
        odds = float(e.best_odds)
        if not settings.odds_min <= odds <= settings.odds_max:
            continue
        p = (float(e.model_probability) + float(e.market_fair_probability)) / 2
        if fam in best and float(best[fam].model_probability) >= p:
            continue
        bet = evaluate_bet(p, odds, kelly_multiplier=settings.kelly_multiplier, max_stake_fraction=EXTRA_STAKE)
        best[fam] = Prediction(
            match_id=e.match_id, model_version=settings.extra_model_version, market=e.market, selection=e.selection,
            model_probability=p, bookmaker=e.best_bookmaker, bookmaker_odds=odds,
            implied_probability=bet.implied_probability, expected_value=bet.expected_value,
            kelly_fraction=EXTRA_STAKE, is_pick_of_day=False, generated_at=now)
    return list(best.values())


def choose(pool: list[Prediction], issued: list[Prediction], per_family: int) -> list[Prediction]:
    """Las más probables de cada familia en el día, sin repetir lo ya emitido."""
    taken = {(p.match_id, family(p.market)) for p in issued}
    left = {f: per_family - sum(1 for p in issued if family(p.market) == f) for f in EXTRA_FAMILIES}
    out = []
    for p in sorted(pool, key=lambda p: -float(p.model_probability)):
        f = family(p.market)
        if (p.match_id, f) in taken or left[f] <= 0:
            continue
        left[f] -= 1
        taken.add((p.match_id, f))
        out.append(p)
    return out
