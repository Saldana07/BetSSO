"""Picks de Europa elegidos por PRECIO: la casa del usuario paga más de lo justo
según las DEMÁS casas. El modelo no interviene.

Regla (precio-v2, 26/12/2026), cuotas 1.50-2.00:
  - justo = mediana de al menos 2 casas distintas de la que paga, sin margen por
    el método de potencia (ml/value_betting/market.py);
  - PICK: paga más de 1 % sobre lo justo, en cualquier mercado que forme una
    partición (1X2, goles, por equipo, hándicap, ambos marcan, córners...);
  - MUY PROBABLE: 60 % o más y paga entre lo justo y +1 %.
Un pick por partido.

Medido con las cuotas guardadas (883 partidos, 14/9-10/12, este mismo código):
  - pick: 129 apuestas, 65.9 % (lo justo era 60.4 %), +13.5 % (t 1.9), CLV cerca de
    +3 %; positivo en sep-oct (+9 %) y en nov-dic (+20 %);
  - muy probable: 49, 67.3 % (justo 64.3 %), +5 % (t 0.5);
  - la regla anterior (margen proporcional, > 2 %) daba la mitad de apuestas.
El resultado no es significativo; lo esperable es parecido al CLV (+2 a +3 %), no +10 %.

Por qué no el modelo: "modelo de 65 % o más y de acuerdo con la casa" en 1X2 y
goles, 2021-2026 con cuotas reales: 1,269 y 355 apuestas, -1.5 % y -3.1 %.

Cuenta solo lo emitido con esta versión: el historial que hizo elegir la regla no
sirve para validarla. Una familia con 50+ líneas claramente en contra se detiene.
"""
from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Match, Odds, Prediction
from jobs.market_evaluation import _by_bookmaker, reference_probabilities
from ml.features.count_stats import ALL_SPECS
from ml.features.poisson_xg import ASIAN_HANDICAP_LINES, TEAM_TOTAL_LINES
from ml.value_betting.ev_kelly import evaluate_bet
from ml.value_betting.market import fair_probabilities
from ml.value_betting.real_odds_check import MIN_FOR_VERDICT, FamilyCheck, _mean_t, family

PRICE_MARKETS = (["1X2", "BTTS"] + [f"OU_{x}" for x in (1.5, 2.5)]
                 + [f"TEAM_OU_{side}_{x}" for side in ("HOME", "AWAY") for x in TEAM_TOTAL_LINES]
                 + [f"AH_{x:+.1f}" for x in ASIAN_HANDICAP_LINES]
                 + [spec.market(x) for spec in ALL_SPECS for x in spec.lines])
PRICE_FAMILIES = frozenset(family(m) for m in PRICE_MARKETS)
TRIAL_MAX_STAKE = 0.005      # 0.5 % de la banca como mucho mientras está a prueba
PROBABLE_MIN = 0.60
PROBABLE_STAKE = 0.0025      # apuesta mínima: al precio justo, Kelly da casi 0
ALL = "TODAS"                # clave de price_check con todos los picks emitidos juntos
_CACHE_SECONDS = 600
_cache: dict[str, tuple[float, dict]] = {}


def trial_open(fam: str, checks: dict[str, FamilyCheck]) -> bool:
    """¿La familia sigue? Sí, salvo que con 50 o más líneas vaya claramente en contra (la familia o la regla entera)."""
    return fam in PRICE_FAMILIES and all(
        checks[k].verdict != "EN_CONTRA" for k in (fam, ALL) if k in checks)


@dataclass
class PricedLine:
    match_id: int
    market: str
    selection: str
    bookmaker: str
    odds: float
    fair: float                  # probabilidad justa según las demás casas

    @property
    def ev(self) -> float:
        return self.fair * self.odds - 1

    def prediction(self, version: str, settings: Settings, now: datetime, max_stake: float) -> Prediction:
        bet = evaluate_bet(self.fair, self.odds, kelly_multiplier=settings.kelly_multiplier, max_stake_fraction=max_stake)
        return Prediction(
            match_id=self.match_id, model_version=version, market=self.market, selection=self.selection,
            model_probability=self.fair, bookmaker=self.bookmaker, bookmaker_odds=self.odds,
            implied_probability=bet.implied_probability, expected_value=bet.expected_value,
            kelly_fraction=bet.kelly_fraction, is_pick_of_day=False, generated_at=now)


def priced_lines(match: Match, odds_for_market: Callable[[str], list[Odds]], settings: Settings,
                 markets: list[str] = PRICE_MARKETS) -> list[PricedLine]:
    """Todas las líneas apostables del partido con su precio justo según las demás casas."""
    out: list[PricedLine] = []
    for market in markets:
        rows = odds_for_market(market)
        by_book = _by_bookmaker(rows)
        refs: dict[str, dict[str, float]] = {}
        for o in rows:
            odds = float(o.odds_value)
            if not settings.bookmaker_allowed(o.bookmaker) or not settings.odds_min <= odds <= settings.odds_max:
                continue
            if o.bookmaker not in refs:
                fair, n = fair_probabilities(market, {b: s for b, s in by_book.items() if b != o.bookmaker}, method="power")
                refs[o.bookmaker] = fair if n >= settings.price_min_references else {}
            p = refs[o.bookmaker].get(o.selection)
            if p is not None and p * odds - 1 <= settings.max_plausible_ev:   # más: cuota mal cargada
                out.append(PricedLine(match.id, market, o.selection, o.bookmaker, odds, p))
    return out


def price_lines(lines: list[PricedLine], settings: Settings, now: datetime) -> list[Prediction]:
    """La mejor línea por precio de cada familia (a lo sumo una)."""
    best: dict[str, PricedLine] = {}
    for x in lines:
        fam = family(x.market)
        if x.ev > settings.price_min_ev and (fam not in best or x.ev > best[fam].ev):
            best[fam] = x
    return [x.prediction(settings.price_model_version, settings, now, TRIAL_MAX_STAKE) for x in best.values()]


def probable_line(lines: list[PricedLine], settings: Settings, now: datetime) -> Prediction | None:
    """La más probable del partido que paga al menos lo justo (sin llegar a pick por precio)."""
    pool = [x for x in lines if x.fair >= PROBABLE_MIN and 0 < x.ev <= settings.price_min_ev]
    if not pool:
        return None
    p = max(pool, key=lambda x: x.fair).prediction(settings.mixed_model_version, settings, now, PROBABLE_STAKE)
    p.kelly_fraction = PROBABLE_STAKE
    return p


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
    out[ALL] = summarize(ALL, [p for p in preds if p.is_pick_of_day], closing)
    _cache[v] = (time.time(), out)
    return out
