"""Plan del día (solo NBA): cómo repartir el presupuesto diario entre las líneas.

Reglas (4/11, tras medir 13 días y el resultado real del usuario):
  - Líneas: las de la NBA con ventaja de precio (Betano/Bwin pagan más que el
    precio justo de las demás casas).
  - Equipos (totales, hándicap, ganador): hasta MAX_TEAM_LINES a TEAM_STAKE.
    Jugadores: hasta MAX_PLAYER_LINES a PLAYER_STAKE; en 13 días iban 13/29 y
    sus cuotas se corrigen en horas (Brunson 2.00 -> 1.57), así que pesan poco
    y se miden aparte hasta tener unas 50.
  - Cuota mínima por línea: por debajo ya no queda ventaja y no se apuesta.
  - Solo se emiten líneas con cuotas frescas y cerca del partido (app/api/plan.py).
  - Diversificación: una línea por jugador, como mucho MAX_PER_GAME por partido
    y una por mercado del partido: más de 233.5 y más de 234.5 son casi la misma
    apuesta (ganan y pierden juntas), y hándicap y ganador van de la mano.
  - El plan emitido no se toca; si después salen líneas nuevas, se agregan.
  - Recuperar pérdidas: NO se sube el monto después de perder (no cambia la
    probabilidad de ganar y agranda las rachas malas).
  - Freno mensual: con pérdidas de STOP_LOSS_DAYS presupuestos en el mes, montos
    de modo prudente.
  - `real` en una línea: lo que el usuario apostó de verdad (monto y cuota; monto
    0 = no la apostó). Si está, manda sobre lo planeado.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

TEAM_STAKE, TEAM_STAKE_PRUDENT = 5_000, 3_000
PLAYER_STAKE, PLAYER_STAKE_PRUDENT = 2_000, 1_000
MAX_TEAM_LINES = 3
MAX_PLAYER_LINES = 2
MAX_PER_GAME = 2
MIN_KEEP_EV = 0.02       # ventaja mínima para seguir apostando la línea
STOP_LOSS_DAYS = 2.0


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


def stake_for(c: Candidate, prudent: bool = False) -> int:
    if c.group:
        return PLAYER_STAKE_PRUDENT if prudent else PLAYER_STAKE
    return TEAM_STAKE_PRUDENT if prudent else TEAM_STAKE


def min_odds(probability: float) -> float:
    """Cuota desde la que la línea conserva MIN_KEEP_EV de ventaja."""
    return math.ceil((1 + MIN_KEEP_EV) / probability * 100) / 100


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


def add_lines(candidates: list[Candidate], day_budget: int, existing: list[dict] | None = None,
              prudent: bool = False) -> list[dict]:
    """Ítems nuevos para el plan (sin tocar `existing`), dentro de los topes."""
    items = list(existing or [])
    new: list[dict] = []
    for c in sorted(candidates, key=lambda c: -c.ev):
        current = items + new
        limit, count = ((MAX_PLAYER_LINES, sum(1 for i in current if i.get("group"))) if c.group
                        else (MAX_TEAM_LINES, sum(1 for i in current if not i.get("group"))))
        stake = stake_for(c, prudent)
        if (c.ev <= 0 or count >= limit or not _fits(c, current)
                or sum(i["stake"] for i in current) + stake > day_budget):
            continue
        new.append({**c.as_dict(), "stake": stake, "min_odds": min_odds(c.probability), "justification": justification(c)})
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


def effective(item: dict) -> tuple[int, float]:
    """(monto, cuota): lo que apostó de verdad si lo registró; si no, lo planeado."""
    real = item.get("real")
    return (real["stake"], real["odds"]) if real else (item["stake"], item["odds"])


def settle_items(items: list[dict], results: dict[tuple[str, int], bool | str | None]) -> tuple[float, int, int, int]:
    """(ganancia, ganadas, perdidas, pendientes) del plan de un día. "VOID" (el
    jugador no jugó) y las líneas no apostadas no cuentan."""
    profit, won, lost, pending = 0.0, 0, 0, 0
    for i in items:
        stake, odds = effective(i)
        r = results.get((i["kind"], i["ref_id"]))
        if stake == 0 or r == "VOID":
            continue
        if r is None:
            pending += 1
        elif r:
            profit += stake * (odds - 1)
            won += 1
        else:
            profit -= stake
            lost += 1
    return profit, won, lost, pending
