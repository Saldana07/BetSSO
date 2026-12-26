"""Prueba con cuotas REALES, por familia de mercado, y CLV.

Por qué: los mercados de conteo (tiros, faltas, tarjetas...) se validaban con
el backtest contra la tasa base, sin cuotas reales de esos mercados. Ganarle a
la tasa base no es ganarle a la casa. Aquí se mide con lo que de verdad
ofrecían las casas, juntando todas las líneas de una familia (FOULS_OU_21.5 ...
FOULS_OU_29.5 cuentan juntas: validar cada línea por separado con t >= 2 deja
pasar algunas por azar).

Apuestas de valor = evaluaciones liquidadas donde el modelo veía ventaja (cuota
y EV dentro de los límites de un pick). Para cada familia:
  - acierto contra lo que exigía la cuota (habilidad) y resultado por apuesta;
  - CLV: precio tomado contra el precio JUSTO del cierre (mediana de las casas
    sin margen en el snapshot CLOSING): odds × p_cierre − 1. Es la señal más
    rápida: dice en semanas lo que el resultado tarda meses en decir.

Veredicto: SIN_MUESTRA (< MIN_FOR_VERDICT), A_FAVOR / EN_CONTRA si t >= 2 /
t <= -2 (CLV si hay al menos MIN_FOR_VERDICT con cierre; si no, el resultado),
y SIN_CERTEZA en medio.
"""
from __future__ import annotations

import math
import re
import time
from collections import defaultdict
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MarketEvaluation, Odds
from ml.value_betting.market import fair_probabilities

MIN_FOR_VERDICT = 50
MIN_FOR_VALIDATION = 100     # = MIN_BACKTEST_BETS: desde aquí la familia valida con cuotas reales
_CACHE_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}


def family(market: str) -> str:
    """"FOULS_OU_23.5" -> "FOULS_OU"; "AH_-0.5" -> "AH"; "1X2" -> "1X2"."""
    return re.sub(r"_[+-]?\d+(\.\d+)?$", "", market)


@dataclass
class FamilyCheck:
    family: str
    n: int
    won: int
    accuracy: float | None
    implied: float | None          # lo que exigía la cuota (media de 1/cuota)
    roi: float | None
    roi_t: float | None
    n_clv: int
    clv: float | None              # media de cuota × p_justa_cierre − 1
    clv_t: float | None
    verdict: str

    def as_dict(self) -> dict:
        return asdict(self)


def _mean_t(xs: list[float]) -> tuple[float | None, float | None]:
    if not xs:
        return None, None
    m = sum(xs) / len(xs)
    if len(xs) < 2:
        return m, None
    var = sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
    se = math.sqrt(var / len(xs))
    return m, (m / se if se > 0 else None)


def closing_fair(db: Session, match_ids: set[int]) -> dict[tuple[int, str, str], float]:
    """{(partido, mercado, selección): probabilidad justa del cierre} (mediana de casas sin margen)."""
    if not match_ids:
        return {}
    by_market: dict[tuple[int, str], dict[str, dict[str, float]]] = defaultdict(dict)
    for o in db.execute(select(Odds).where(Odds.match_id.in_(match_ids), Odds.snapshot_type == "CLOSING")).scalars():
        by_market[(o.match_id, o.market)].setdefault(o.bookmaker, {})[o.selection] = float(o.odds_value)
    out: dict[tuple[int, str, str], float] = {}
    for (mid, market), books in by_market.items():
        fair, _ = fair_probabilities(market, books, method="power")
        for sel, p in fair.items():
            out[(mid, market, sel)] = p
    return out


def check(db: Session, version: str, settings) -> dict[str, FamilyCheck]:
    """Prueba por familia para una versión del modelo (con caché de unos minutos)."""
    hit = _cache.get(version)
    if hit and time.time() - hit[0] < _CACHE_SECONDS:
        return hit[1]
    rows = db.execute(select(MarketEvaluation).where(
        MarketEvaluation.model_version == version, MarketEvaluation.is_win.isnot(None),
        MarketEvaluation.best_odds > 1.0)).scalars().all()
    bets = [e for e in rows if settings.odds_min <= float(e.best_odds) <= settings.odds_max
            and settings.min_pick_ev <= float(e.expected_value) <= settings.max_plausible_ev]
    fair_close = closing_fair(db, {e.match_id for e in bets})
    groups: dict[str, list[MarketEvaluation]] = defaultdict(list)
    for e in bets:
        groups[family(e.market)].append(e)
    out: dict[str, FamilyCheck] = {}
    for fam, es in groups.items():
        n = len(es)
        won = sum(1 for e in es if e.is_win)
        profits = [(float(e.best_odds) - 1) if e.is_win else -1.0 for e in es]
        roi, roi_t = _mean_t(profits)
        clvs = [float(e.best_odds) * fair_close[(e.match_id, e.market, e.selection)] - 1
                for e in es if (e.match_id, e.market, e.selection) in fair_close]
        clv, clv_t = _mean_t(clvs)
        if n < MIN_FOR_VERDICT:
            verdict = "SIN_MUESTRA"
        else:
            t = clv_t if len(clvs) >= MIN_FOR_VERDICT else roi_t
            verdict = "SIN_CERTEZA" if t is None else "A_FAVOR" if t >= 2 else "EN_CONTRA" if t <= -2 else "SIN_CERTEZA"
        out[fam] = FamilyCheck(
            family=fam, n=n, won=won, accuracy=won / n if n else None,
            implied=sum(1 / float(e.best_odds) for e in es) / n if n else None,
            roi=roi, roi_t=roi_t, n_clv=len(clvs), clv=clv, clv_t=clv_t, verdict=verdict)
    _cache[version] = (time.time(), out)
    return out
