"""Cuota de AHORA de una línea NBA en una casa (la última foto guardada).

Un pick emitido conserva la cuota con la que se emitió (así se cuenta y se
liquida, ver ml/value_betting/picks.py), pero el usuario apuesta a la cuota
de ahora: el 20/11 la página mostraba cuotas más altas que las de Betano
porque la de emisión ya se había movido. Esto da la cuota vigente para
mostrarla al lado y avisar si ya no llega a la cuota mínima.

Si la última foto de la casa ya no trae esa línea (la casa la movió, por
ejemplo de 219.5 a 221.5), la cuota es None: esa línea ya no se ofrece.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import NbaOdds, NbaPropOdds


@dataclass
class Price:
    odds: float | None      # None: la casa ya no ofrece esa línea
    at: datetime            # cuándo se tomó la foto


def _prop(market: str) -> tuple[int, str, float] | None:
    from jobs.nba_props import parse_props_market
    return parse_props_market(market)


def current_prices(db: Session, keys: list[tuple[str, str, str, str]]) -> dict[tuple[str, str, str, str], Price]:
    """{(partido, mercado, selección, casa): Price} con la última foto de esa casa."""
    out: dict = {}
    keys = [k for k in keys if k[3]]
    if not keys:
        return out
    games = {k[0] for k in keys}
    for table in (NbaOdds, NbaPropOdds):
        mine = [k for k in keys if (_prop(k[1]) is not None) == (table is NbaPropOdds)]
        if not mine:
            continue
        books = {k[3] for k in mine}
        last = {(g, b): at for g, b, at in db.execute(
            select(table.game_id, table.bookmaker, func.max(table.recorded_at))
            .where(table.game_id.in_(games), table.bookmaker.in_(books), table.snapshot == "LIVE")
            .group_by(table.game_id, table.bookmaker)).all()}
        for k in mine:
            at = last.get((k[0], k[3]))
            if at is None:
                continue
            if table is NbaOdds:
                q = select(NbaOdds.odds_value).where(
                    NbaOdds.game_id == k[0], NbaOdds.bookmaker == k[3], NbaOdds.recorded_at == at,
                    NbaOdds.snapshot == "LIVE", NbaOdds.market == k[1], NbaOdds.selection == k[2])
            else:
                pid, stat, line = _prop(k[1])
                q = select(NbaPropOdds.odds_value).where(
                    NbaPropOdds.game_id == k[0], NbaPropOdds.bookmaker == k[3], NbaPropOdds.recorded_at == at,
                    NbaPropOdds.snapshot == "LIVE", NbaPropOdds.player_id == pid, NbaPropOdds.stat == stat,
                    NbaPropOdds.line == line, NbaPropOdds.side == k[2])
            value = db.execute(q.limit(1)).scalar()
            out[k] = Price(float(value) if value is not None else None, at)
    return out
