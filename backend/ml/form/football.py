"""Fútbol: ataque y defensa de cada equipo con dos velocidades.

Cada equipo tiene un rating de ataque y uno de defensa (en logaritmo, 0 = el
promedio de su liga) que se actualiza después de cada partido con el error
entre los goles que hizo y los que se esperaban (el gradiente de Poisson):

    goles esperados del local = media_local_liga · e^(ataque_local + defensa_visitante)

Se llevan DOS juegos de ratings:
  - lento: aprende poco de cada partido, es el historial largo del equipo;
  - rápido: aprende mucho, es la forma de los últimos partidos (la actualidad).

El pronóstico mezcla los dos: rating = lento + mezcla · (rápido − lento). Con
mezcla 1 manda solo la racha; con 0, solo el historial. Las tasas y la mezcla
se eligen con el historial (ml/form/backtest.py), sin mirar el futuro.

Con los goles esperados, la matriz de marcadores de Poisson da todos los
mercados de goles (1X2, doble oportunidad, más/menos, ambos marcan, goles de
cada equipo).
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from ml.features.poisson_xg import extended_market_probabilities

DEFAULT_MU = (1.45, 1.15)   # goles por partido del local y del visitante antes de ver la liga
GOAL_CAP = 5                # un 7-0 no debe mover el rating como siete goles normales
MIN_MATCHES = 8             # con menos partidos el rating es casi el valor inicial


@dataclass(frozen=True)
class FormParams:
    # Por defecto, lo que eligió el historial (data/form/football_validation.json).
    slow: float = 0.01         # tasa del historial
    fast: float = 0.06         # tasa de la forma reciente
    mix: float = 0.25          # peso de la forma reciente
    league_rate: float = 0.005  # cómo se mueve el promedio de goles de la liga

    def as_dict(self) -> dict[str, float]:
        return {"slow": self.slow, "fast": self.fast, "mix": self.mix, "league_rate": self.league_rate}


class FormRatings:
    """Ratings en línea: se alimentan partido a partido en orden de fecha."""

    def __init__(self, params: FormParams | None = None):
        self.p = params or FormParams()
        # [ataque_lento, defensa_lenta, ataque_rápido, defensa_rápida]
        self.r: dict = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        self.n: dict = defaultdict(int)
        self.mu: dict = {}
        self.last: dict = {}            # último partido de cada equipo (fecha)
        self.recent: dict = defaultdict(list)   # últimos resultados: "G", "E", "P"

    def _rating(self, team, k: int) -> float:
        r = self.r[team]
        return r[k] + self.p.mix * (r[k + 2] - r[k])

    def expected_goals(self, league, home, away) -> tuple[float, float]:
        mu_h, mu_a = self.mu.get(league, DEFAULT_MU)
        lam_h = mu_h * math.exp(self._rating(home, 0) + self._rating(away, 1))
        lam_a = mu_a * math.exp(self._rating(away, 0) + self._rating(home, 1))
        return lam_h, lam_a

    def known(self, team) -> bool:
        return self.n[team] >= MIN_MATCHES

    def update(self, league, home, away, home_goals: int, away_goals: int, when=None) -> None:
        mu_h, mu_a = self.mu.get(league, DEFAULT_MU)
        gh, ga = min(home_goals, GOAL_CAP), min(away_goals, GOAL_CAP)
        rh, ra = self.r[home], self.r[away]
        for k, rate in ((0, self.p.slow), (2, self.p.fast)):
            lam_h = mu_h * math.exp(rh[k] + ra[k + 1])
            lam_a = mu_a * math.exp(ra[k] + rh[k + 1])
            eh, ea = gh - lam_h, ga - lam_a
            rh[k] += rate * eh
            ra[k + 1] += rate * eh
            ra[k] += rate * ea
            rh[k + 1] += rate * ea
        lr = self.p.league_rate
        self.mu[league] = (mu_h + lr * (home_goals - mu_h), mu_a + lr * (away_goals - mu_a))
        self.n[home] += 1
        self.n[away] += 1
        if when is not None:
            self.last[home] = self.last[away] = when
        res_h = "G" if home_goals > away_goals else "E" if home_goals == away_goals else "P"
        res_a = {"G": "P", "E": "E", "P": "G"}[res_h]
        for team, res in ((home, res_h), (away, res_a)):
            self.recent[team] = (self.recent[team] + [res])[-5:]

    def form_note(self, team) -> dict:
        """Lo que se muestra de la actualidad del equipo: últimos 5 resultados y
        cuánto rinde ahora frente a su historial (en % de goles)."""
        r = self.r[team]
        return {
            "last5": "".join(self.recent[team]),
            "attack_trend": math.exp(r[2] - r[0]) - 1,    # + = marca más que de costumbre
            "defense_trend": math.exp(r[3] - r[1]) - 1,   # + = recibe más que de costumbre
        }

    def market_probabilities(self, league, home, away) -> dict[str, float]:
        lam_h, lam_a = self.expected_goals(league, home, away)
        probs = extended_market_probabilities(lam_h, lam_a)
        return {k: v for k, v in probs.items() if not k.startswith("EXACT_SCORE")}
