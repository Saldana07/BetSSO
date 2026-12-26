"""Goles, córners y faltas A PRUEBA (pedido del usuario, 27/11/2026).

No son picks: van en su sección, con apuesta mínima y contador propio.

Desde el 26/12/2026 (extra-v2) sale la línea que MENOS se aleja del precio justo de
las demás casas, y solo si pierde 2 % o menos. La versión anterior elegía "la más
probable" sin mirar el precio: 82 jugadas, -2.2 % (goles -10.5 %). En las
cuotas guardadas, las líneas de cualquier mercado con ese límite quedaron
alrededor de lo justo (543, CLV +0.6 %).
"""
from __future__ import annotations

from datetime import datetime

from app.core.config import Settings
from app.models import Prediction
from ml.value_betting.price_lines import PricedLine
from ml.value_betting.real_odds_check import family

EXTRA_FAMILIES = {"OU": "Goles", "CORNERS_OU": "Córners", "FOULS_OU": "Faltas"}
EXTRA_STAKE = 0.0025        # apuesta mínima: 0.25 % de la banca
EXTRA_MIN_EV = -0.02


def extra_lines(lines: list[PricedLine], settings: Settings, now: datetime) -> list[Prediction]:
    """A lo sumo una línea por familia del partido: la mejor pagada entre 1.50 y 2.00."""
    best: dict[str, PricedLine] = {}
    for x in lines:
        fam = family(x.market)
        if fam in EXTRA_FAMILIES and x.ev >= EXTRA_MIN_EV and (fam not in best or x.ev > best[fam].ev):
            best[fam] = x
    out = [x.prediction(settings.extra_model_version, settings, now, EXTRA_STAKE) for x in best.values()]
    for p in out:
        p.kelly_fraction = EXTRA_STAKE
    return out


def choose(pool: list[Prediction], issued: list[Prediction], per_family: int) -> list[Prediction]:
    """Las mejor pagadas de cada familia en el día, sin repetir lo ya emitido."""
    taken = {(p.match_id, family(p.market)) for p in issued}
    left = {f: per_family - sum(1 for p in issued if family(p.market) == f) for f in EXTRA_FAMILIES}
    out = []
    for p in sorted(pool, key=lambda p: -float(p.expected_value)):
        f = family(p.market)
        if (p.match_id, f) in taken or left[f] <= 0:
            continue
        left[f] -= 1
        taken.add((p.match_id, f))
        out.append(p)
    return out
