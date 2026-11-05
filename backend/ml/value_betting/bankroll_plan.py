"""Plan del día (solo NBA): cómo repartir el presupuesto diario entre las líneas.

Pedido del usuario: líneas de la NBA (equipos y jugadores), las que haya y
con el monto que convenga, sin pasar de $30.000 COP diarios.

  - Líneas: todas las de la NBA del día con ventaja de precio (Betano/Bwin pagan
    más que el precio justo de las demás casas; es la regla de los picks NBA,
    la que ha dado resultado), no solo los picks principales.
  - Monto por línea según su ventaja: MIN_STAKE con poca ventaja hasta
    MAX_PER_LINE con FULL_STAKE_EV o más. Si la suma pasa del presupuesto, se
    reduce en proporción y, si hace falta, se quitan las de menos ventaja.
  - Diversificación: una línea por jugador, como mucho MAX_PER_GAME por partido
    y una por mercado del partido: más de 233.5 y más de 234.5 son casi la misma
    apuesta (ganan y pierden juntas), y hándicap y ganador van de la mano.
  - El plan emitido no se toca; si después salen líneas nuevas, se agregan
    con lo que quede del presupuesto.
  - Recuperar pérdidas: NO se sube el monto después de perder (no cambia la
    probabilidad de ganar y agranda las rachas malas). La pérdida se recupera
    jugando cada día solo líneas con ventaja; el plan muestra cuánto falta.
  - Freno mensual: con pérdidas de STOP_LOSS_DAYS presupuestos en el mes, modo
    prudente (mitad del presupuesto).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

MAX_PER_LINE = 10_000
MIN_STAKE = 2_000
FULL_STAKE_EV = 0.06     # con esta ventaja o más, el monto máximo por línea
MAX_PER_GAME = 2
STOP_LOSS_DAYS = 2.0
ROUND_TO = 1000          # COP


@dataclass
class Candidate:
    kind: str            # nba (antes también futbol)
    ref_id: int
    event: str           # partido
    group: str | None    # jugador (una línea por jugador); None en líneas de equipo
    section: str         # NBA | NBA jugadores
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


def stake_for(ev: float) -> int:
    raw = MAX_PER_LINE * min(1.0, max(ev, 0.0) / FULL_STAKE_EV)
    return int(min(MAX_PER_LINE, max(MIN_STAKE, round(raw / ROUND_TO) * ROUND_TO)))


def justification(c: Candidate) -> str:
    who = f"{c.player}: " if c.player else ""
    return (f"{who}Betano paga {c.odds:.2f} y el precio justo de las demás casas da {c.probability:.0%} "
            f"(la cuota pide {c.implied:.0%}): ventaja de {c.ev * 100:+.1f} %. Es la regla de precio de los picks NBA; "
            "la opinión del modelo no entra porque, medida contra los cierres, se equivoca más que la casa.")


def line_family(market: str) -> str:
    """Líneas que ganan y pierden juntas: todos los totales del partido; hándicap
    y ganador; cada jugador va aparte (una línea por jugador, ver `group`)."""
    if market.startswith("TOTAL_"):
        return "TOTAL"
    if market == "ML" or market.startswith("SPREAD_"):
        return "SIDE"
    return market


def _fits(c: Candidate, items: list[dict]) -> bool:
    if any(i["kind"] == c.kind and i["ref_id"] == c.ref_id for i in items):
        return False
    if c.group and any(i.get("group") == c.group for i in items):
        return False
    same_game = [i for i in items if i["event"] == c.event]
    if any(line_family(i["market"]) == line_family(c.market) for i in same_game):
        return False
    return len(same_game) < MAX_PER_GAME


def has_repeated_lines(items: list[dict]) -> bool:
    keys = [(i["event"], line_family(i["market"])) for i in items]
    return len(keys) != len(set(keys))


def as_candidate(item: dict) -> Candidate:
    return Candidate(**{f: item.get(f) for f in Candidate.__dataclass_fields__})


def day_budget_for(budget: int, month_profit: float) -> tuple[int, bool]:
    prudent = month_profit <= -STOP_LOSS_DAYS * budget
    return (budget // 2 if prudent else budget), prudent


def add_lines(candidates: list[Candidate], day_budget: int, existing: list[dict] | None = None) -> list[dict]:
    """Ítems nuevos para el plan (sin tocar `existing`), dentro de lo que queda del presupuesto."""
    items = list(existing or [])
    new: list[dict] = []
    for c in sorted(candidates, key=lambda c: -c.ev):
        if c.ev <= 0 or not _fits(c, items + new):
            continue
        new.append({**c.as_dict(), "stake": stake_for(c.ev), "justification": justification(c)})
    left = day_budget - sum(i["stake"] for i in items)
    # Si no alcanza: se reduce en proporción y, si aun así no cabe, se quitan las de menos ventaja.
    while new and sum(i["stake"] for i in new) > left:
        total = sum(i["stake"] for i in new)
        scaled = [max(MIN_STAKE, int(i["stake"] * left / total) // ROUND_TO * ROUND_TO) for i in new]
        if sum(scaled) <= left:
            for i, s in zip(new, scaled):
                i["stake"] = s
            break
        new.pop()   # la de menos ventaja
    return new


def summarize(items: list[dict], budget: int, day_budget: int, prudent: bool) -> dict:
    total = sum(i["stake"] for i in items)
    return {
        "budget": budget,
        "day_budget": day_budget,
        "prudent": prudent,
        "items": items,
        "total_stake": total,
        "potential_return": sum(i["stake"] * i["odds"] for i in items),
        "expected_profit": sum(i["stake"] * i["ev"] for i in items),
        "risk": "Bajo" if total <= day_budget / 2 else "Moderado",
    }


def recovery(month_profit: float, expected_today: float) -> dict | None:
    """Cuánto va el mes en contra y en cuántos días se recupera con la ventaja
    esperada de hoy (sin subir montos)."""
    if month_profit >= 0:
        return None
    days = math.ceil(-month_profit / expected_today) if expected_today > 0 else None
    return {"deficit": -month_profit, "days_at_today_rate": days}


def settle_items(items: list[dict], results: dict[tuple[str, int], bool | str | None]) -> tuple[float, int, int, int]:
    """(ganancia, ganadas, perdidas, pendientes) del plan de un día. "VOID" (el
    jugador no jugó): la casa devuelve la apuesta, no cuenta para nada."""
    profit, won, lost, pending = 0.0, 0, 0, 0
    for i in items:
        r = results.get((i["kind"], i["ref_id"]))
        if r is None:
            pending += 1
        elif r == "VOID":
            continue
        elif r:
            profit += i["stake"] * (i["odds"] - 1)
            won += 1
        else:
            profit -= i["stake"]
            lost += 1
    return profit, won, lost, pending
