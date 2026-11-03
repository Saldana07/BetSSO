"""Plan del día: cómo repartir el presupuesto diario entre los picks.

Reglas (pedido del usuario: $30.000 COP diarios como máximo, stake 1 a 3):
  - Solo picks del día que el sistema ya emitió (ventaja positiva, cuota en el
    rango de los picks), apuestas SENCILLAS: una combinada suma el margen de la
    casa de cada selección.
  - Hasta 3 apuestas, una por partido. Primero las validadas (Europa), luego
    por ventaja.
  - Unidad = presupuesto / 6. Stake por ventaja: 1 unidad (< 3 %), 2 (3–6 %),
    3 (≥ 6 %); los apartados experimentales (Colombia, NBA) como mucho 2.
    Si la suma pasa de 6 unidades se reduce en proporción: nunca más del
    presupuesto.
  - Freno mensual: si en el mes se perdió 2 presupuestos diarios o más, modo
    prudente (mitad del presupuesto). Nunca se sube lo apostado para
    recuperar pérdidas.
  - Sin picks, no se apuesta.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

UNITS_PER_DAY = 6
MAX_BETS = 3
STOP_LOSS_DAYS = 2.0     # pérdidas del mes, en presupuestos diarios, que activan el modo prudente
ROUND_TO = 1000          # COP


@dataclass
class Candidate:
    kind: str            # futbol | nba
    ref_id: int
    event: str           # para no repetir partido
    section: str         # Europa | Colombia | NBA | NBA jugadores
    league: str
    home: str
    away: str
    kickoff: str
    market: str
    selection: str
    player: str | None
    bookmaker: str | None
    odds: float
    probability: float
    implied: float
    ev: float
    validated: bool

    def as_dict(self) -> dict:
        return asdict(self)


def units_for(c: Candidate) -> int:
    u = 3 if c.ev >= 0.06 else 2 if c.ev >= 0.03 else 1
    return u if c.validated else min(u, 2)


def justification(c: Candidate) -> str:
    base = (f"El sistema le da {c.probability:.0%} y la cuota {c.odds:.2f} pide {c.implied:.0%}: "
            f"ventaja de {c.ev * 100:+.1f} %.")
    if c.section == "Europa":
        return base + " Mercado validado con historial (tiros, faltas y tarjetas son donde el modelo mostró ventaja)."
    if c.section == "Colombia":
        return base + " Apartado colombiano: experimental, se mide con su propio contador."
    return base + " En la NBA la ventaja es de precio: tu casa paga más que el precio justo de las demás."


def build_plan(candidates: list[Candidate], budget: int, month_profit: float) -> dict:
    prudent = month_profit <= -STOP_LOSS_DAYS * budget
    day_budget = budget // 2 if prudent else budget
    chosen, seen = [], set()
    for c in sorted(candidates, key=lambda c: (not c.validated, -c.ev)):
        if c.event in seen:
            continue
        chosen.append(c)
        seen.add(c.event)
        if len(chosen) == MAX_BETS:
            break
    units = [units_for(c) for c in chosen]
    unit_value = day_budget / UNITS_PER_DAY
    scale = min(1.0, UNITS_PER_DAY / sum(units)) if units else 1.0
    items = []
    for c, u in zip(chosen, units):
        stake = int(round(u * scale * unit_value / ROUND_TO) * ROUND_TO)
        stake = max(stake, ROUND_TO)
        items.append({**c.as_dict(), "units": u, "stake": stake, "justification": justification(c)})
    while items and sum(i["stake"] for i in items) > day_budget:      # redondeos: nunca pasar el presupuesto
        max(items, key=lambda i: i["stake"])["stake"] -= ROUND_TO
    total = sum(i["stake"] for i in items)
    return {
        "budget": budget,
        "day_budget": day_budget,
        "prudent": prudent,
        "items": items,
        "total_stake": total,
        "potential_return": sum(i["stake"] * i["odds"] for i in items),
        "expected_profit": sum(i["stake"] * i["ev"] for i in items),
        "risk": "Bajo" if items and total <= day_budget / 2 and all(i["validated"] for i in items) else "Moderado",
    }


def settle_items(items: list[dict], results: dict[tuple[str, int], bool | None]) -> tuple[float, int, int]:
    """(ganancia, ganadas, pendientes) del plan de un día."""
    profit, won, pending = 0.0, 0, 0
    for i in items:
        r = results.get((i["kind"], i["ref_id"]))
        if r is None:
            pending += 1
        elif r:
            profit += i["stake"] * (i["odds"] - 1)
            won += 1
        else:
            profit -= i["stake"]
    return profit, won, pending
