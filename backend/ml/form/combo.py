"""Cómo se arma la combinada a partir de las selecciones candidatas.

Reglas (las mismas en la prueba con el historial y en el día a día):
  - Cada selección: cuota 1.25–2.20, probabilidad del modelo de forma ≥ 50 %
    y ventaja (prob × cuota − 1) entre +3 % y +10 %. Cuando el modelo se
    aleja más de la casa casi siempre es él el que se equivoca: en 2022-2026
    elegir las de mayor ventaja (hasta +25 %) acertaba el 20 % de las
    combinadas cuando el modelo decía 31 %.
  - Una sola selección por partido: dos del mismo partido no son
    independientes y la cuota combinada engañaría.
  - Todas en la MISMA casa (una combinada no se puede repartir entre casas).
  - De 2 a 3 selecciones, cuota total entre 1.80 y 6.00 y probabilidad total
    ≥ 25 %. Entre las que cumplen, la MÁS PROBABLE (a igualdad, la de más
    ventaja): en el historial acertó 35 % de las veces en vez de 20 %, con el
    mismo resultado (ninguna regla le ganó a la casa; ver ml/form/backtest.py).

Probabilidad total = producto de las probabilidades (partidos distintos se
toman como independientes); ventaja total = probabilidad total × cuota total − 1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from math import prod

LEG_ODDS = (1.25, 2.20)
LEG_MIN_PROB = 0.50
LEG_MIN_EV = 0.03
LEG_MAX_EV = 0.10
COMBO_LEGS = (2, 3)
COMBO_ODDS = (1.80, 6.00)
COMBO_MIN_PROB = 0.25
POOL_SIZE = 15   # candidatas por casa que se combinan (las de más ventaja)


@dataclass
class Leg:
    event: object          # el partido: dos selecciones del mismo evento no se combinan
    market: str
    selection: str
    bookmaker: str
    odds: float
    prob: float
    info: dict = field(default_factory=dict)

    @property
    def ev(self) -> float:
        return self.prob * self.odds - 1


@dataclass
class Combo:
    legs: list[Leg]

    @property
    def odds(self) -> float:
        return prod(l.odds for l in self.legs)

    @property
    def prob(self) -> float:
        return prod(l.prob for l in self.legs)

    @property
    def ev(self) -> float:
        return self.prob * self.odds - 1

    @property
    def bookmaker(self) -> str:
        return self.legs[0].bookmaker


def leg_ok(leg: Leg) -> bool:
    return (LEG_ODDS[0] <= leg.odds <= LEG_ODDS[1] and leg.prob >= LEG_MIN_PROB
            and LEG_MIN_EV <= leg.ev <= LEG_MAX_EV)


def candidate_legs(legs: list[Leg]) -> list[Leg]:
    """Las que pasan las reglas; de cada partido y casa, la de más ventaja."""
    best: dict = {}
    for leg in legs:
        if not leg_ok(leg):
            continue
        key = (leg.bookmaker, leg.event)
        if key not in best or leg.ev > best[key].ev:
            best[key] = leg
    return sorted(best.values(), key=lambda l: l.ev, reverse=True)


def best_combo(legs: list[Leg]) -> Combo | None:
    """La combinada más probable que cumple las reglas, o None."""
    by_book: dict[str, list[Leg]] = {}
    for leg in candidate_legs(legs):
        by_book.setdefault(leg.bookmaker, []).append(leg)
    best: Combo | None = None
    for pool in by_book.values():
        pool = pool[:POOL_SIZE]
        for n in COMBO_LEGS:
            for chosen in combinations(pool, n):
                if len({l.event for l in chosen}) < n:
                    continue
                c = Combo(list(chosen))
                if not COMBO_ODDS[0] <= c.odds <= COMBO_ODDS[1] or c.prob < COMBO_MIN_PROB:
                    continue
                if best is None or (c.prob, c.ev) > (best.prob, best.ev):
                    best = c
    if best is not None:
        best.legs.sort(key=lambda l: l.ev, reverse=True)
    return best
