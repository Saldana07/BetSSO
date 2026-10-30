"""Expected Value y Criterio de Kelly (fraccional) para value betting."""
from dataclasses import dataclass


@dataclass
class ValueBet:
    model_probability: float
    bookmaker_odds: float
    implied_probability: float
    expected_value: float
    kelly_fraction: float


def implied_probability(odds: float) -> float:
    if odds <= 1.0:
        return 1.0
    return 1.0 / odds


def expected_value(model_probability: float, odds: float) -> float:
    """EV por unidad apostada: (prob_modelo * cuota) - 1.

    EV > 0 significa que el modelo considera el evento más probable de lo
    que sugiere la cuota de la casa (ineficiencia de mercado / value bet).
    """
    return (model_probability * odds) - 1.0


def kelly_criterion(
    model_probability: float,
    odds: float,
    kelly_multiplier: float = 0.25,
    max_stake_fraction: float = 0.05,
    fraction_cap: float | None = None,
) -> float:
    """Kelly fraccional: f* = (bp - q) / b * kelly_multiplier, capado a `max_stake_fraction`
    por gestión estricta de riesgo.

    b = odds - 1 (ganancia neta por unidad), p = prob modelo, q = 1 - p.
    Se renombra `fraction_cap` a `kelly_multiplier` (fracción del Kelly completo, ej. 0.25)
    y `max_stake_fraction` actúa como el tope real de fracción de bankroll por apuesta (ej. 0.05).
    """
    if fraction_cap is not None:
        kelly_multiplier = fraction_cap

    if odds <= 1.0:
        return 0.0

    b = odds - 1.0
    p = model_probability
    q = 1.0 - p
    if b <= 0:
        return 0.0

    full_kelly = (b * p - q) / b
    if full_kelly <= 0:
        return 0.0

    stake = full_kelly * kelly_multiplier
    return min(stake, max_stake_fraction)


def closing_line_value(taken_odds: float, closing_odds: float) -> float:
    """Closing Line Value: cuánto mejor fue la cuota que tomamos respecto a la
    de cierre. Positivo = el mercado se movió a nuestro favor tras apostar.

    Es la medida profesional de ventaja porque converge mucho más rápido que
    el P&L: acertar o fallar un partido es azar, pero tomar sistemáticamente
    precios mejores que el cierre no lo es. Tomar 2.00 y que cierre en 1.85
    da +8.1%: el mercado terminó dándonos la razón aunque el partido se
    pierda. Si el CLV medio es negativo, no hay ventaja aunque se acierten
    rachas.
    """
    if closing_odds <= 0:
        return 0.0
    return taken_odds / closing_odds - 1.0


def evaluate_bet(
    model_probability: float,
    odds: float,
    kelly_multiplier: float = 0.25,
    max_stake_fraction: float = 0.05,
    fraction_cap: float | None = None,
) -> ValueBet:
    if fraction_cap is not None:
        kelly_multiplier = fraction_cap
    return ValueBet(
        model_probability=model_probability,
        bookmaker_odds=odds,
        implied_probability=implied_probability(odds),
        expected_value=expected_value(model_probability, odds),
        kelly_fraction=kelly_criterion(
            model_probability, odds,
            kelly_multiplier=kelly_multiplier,
            max_stake_fraction=max_stake_fraction,
        ),
    )


def is_safe_bet_candidate(
    odds: float,
    expected_val: float,
    historical_skill: float | None,
    n_bets: int | None = None,
    is_simulated: bool = False,
    odds_min: float = 1.50,
    odds_max: float = 2.00,
    min_ev: float = 0.0,
    min_historical_skill: float = 0.0,
    min_backtest_bets: int = 100,
    max_ev: float | None = None,
    require_validation: bool = True,
) -> bool:
    """Filtro estricto para el pick del día: rango de cuota + EV positivo +
    habilidad demostrada en el mercado + muestra suficiente (n_bets >= MIN_BACKTEST_BETS)
    + validación con cuotas reales (no mercado simulado) + techo de EV plausible.
    """
    if not (odds_min <= odds <= odds_max):
        return False
    if expected_val <= min_ev:
        return False
    if max_ev is not None and expected_val > max_ev:
        return False

    if require_validation:
        if is_simulated:
            return False
        if historical_skill is None or historical_skill < min_historical_skill:
            return False
        if n_bets is None or n_bets < min_backtest_bets:
            return False
        return True
    else:
        if historical_skill is not None and historical_skill < min_historical_skill:
            return False
        return True
