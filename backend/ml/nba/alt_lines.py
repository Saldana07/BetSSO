"""Probabilidad de una línea alternativa de jugador anclada al mercado.

Betano ofrece líneas de un solo lado ("Más de 14.5 puntos" a 1.45) sin su
contraria: sin los dos lados no se le puede quitar el margen. Lo que sí hay es
la línea principal del jugador con los dos lados (18.5 más/menos), y de ella
sale el precio justo de las casas.

Ancla: se busca la media `mu` con la que la distribución del modelo de
jugadores (binomial negativa, ml/nba/props.py) da en la línea principal
exactamente el precio justo del mercado, y con esa `mu` se lee la línea
alternativa. El mercado pone el nivel y el modelo solo la forma (cuánto se
dispersa la estadística), así que no entra la opinión del modelo sobre el
jugador (w = 0, ver bet-honesty-stance).

Medido en los partidos ya jugados antes de usarlo: ver `python -m ml.nba.alt_lines`.
"""
from __future__ import annotations

import json
from pathlib import Path

from ml.nba.props import prob, prob_over


def implied_mean(line: float, p_over: float, alpha: float) -> float | None:
    """Media con la que P(más de `line`) = p_over (bisección: crece con la media)."""
    if not 0.02 < p_over < 0.98:
        return None
    lo, hi = 0.05, max(5.0, line * 4 + 10)
    if prob_over(hi, line, alpha) < p_over:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if prob_over(mid, line, alpha) < p_over:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def anchored_probability(main_line: float, main_fair_over: float, line: float, side: str, alpha: float) -> float | None:
    mu = implied_mean(main_line, main_fair_over, alpha)
    return None if mu is None else float(prob(mu, line, side, alpha))


def main_lines(evals) -> dict[tuple[str, int, str], tuple[float, float]]:
    """{(partido, jugador, estadística): (línea principal, prob. justa de MÁS)}
    de las evaluaciones con precio justo; con varias, la más pareja (cerca de 50 %)."""
    from jobs.nba_props import parse_props_market

    out: dict = {}
    for e in evals:
        prop = parse_props_market(e.market)
        if prop is None or e.market_fair_probability is None:
            continue
        p_over = float(e.market_fair_probability) if e.selection == "OVER" else 1 - float(e.market_fair_probability)
        key = (e.game_id, prop[0], prop[1])
        if key not in out or abs(p_over - 0.5) < abs(out[key][1] - 0.5):
            out[key] = (prop[2], p_over)
    return out


def collect_rows() -> list:
    """Líneas alternativas de Betano/Bwin (un solo lado, cuota 1.25-1.60) de los
    partidos ya jugados: probabilidad anclada contra lo que pasó."""
    import numpy as np
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.database import SessionLocal
    from app.models import NbaGame, NbaPlayerGame, NbaPropOdds
    from jobs.nba_props import actual_value
    from ml.nba.props import load_props_model
    from ml.value_betting.market import fair_probabilities

    settings = get_settings()
    alphas = load_props_model()["alphas"]
    db = SessionLocal()
    rows = []
    try:
        games = db.execute(select(NbaGame).where(NbaGame.status == "FINISHED", NbaGame.id.in_(
            select(NbaPropOdds.game_id).where(NbaPropOdds.snapshot == "LIVE").distinct()))).scalars().all()
        for g in games:
            odds = db.execute(select(NbaPropOdds).where(
                NbaPropOdds.game_id == g.id, NbaPropOdds.snapshot == "LIVE", NbaPropOdds.player_id.isnot(None),
                NbaPropOdds.recorded_at <= g.tipoff_utc)).scalars().all()
            last = {}
            for o in odds:
                k = (o.source, o.bookmaker)
                if k not in last or o.recorded_at > last[k]:
                    last[k] = o.recorded_at
            book: dict = {}
            for o in odds:
                if o.recorded_at == last[(o.source, o.bookmaker)]:
                    book.setdefault((o.player_id, o.stat, float(o.line)), {}).setdefault(o.bookmaker, {})[o.side] = float(o.odds_value)
            mains: dict = {}
            for (pid, stat, line), books in book.items():
                fair, n = fair_probabilities("TOTAL_0.5", books)
                if n and stat in alphas:
                    cur = mains.get((pid, stat))
                    if cur is None or abs(fair["OVER"] - 0.5) < abs(cur[1] - 0.5):
                        mains[(pid, stat)] = (line, fair["OVER"])
            for (pid, stat, line), books in book.items():
                if (pid, stat) not in mains or line != int(line) + 0.5:
                    continue
                for bk, sides in books.items():
                    if not settings.bookmaker_allowed(bk) or len(sides) != 1:
                        continue
                    side, o = next(iter(sides.items()))
                    if not 1.25 <= o <= 1.60:
                        continue
                    p = anchored_probability(*mains[(pid, stat)], line, side, alphas[stat])
                    pg = db.get(NbaPlayerGame, (g.id, pid))
                    if p is None or pg is None or float(pg.minutes or 0) <= 0:
                        continue
                    v = actual_value(pg, stat)
                    rows.append((g.game_date, p, o, float(v > line if side == "OVER" else v < line)))
    finally:
        db.close()
    return rows


CALIBRATION_PATH = Path(__file__).resolve().parents[2] / "data" / "nba_alt_lines.json"


def _logit(p):
    import numpy as np
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def fit_calibration(p, y) -> tuple[float, float]:
    """a + b * logit(p) por regresión logística (Newton)."""
    import numpy as np
    x = np.column_stack([np.ones(len(p)), _logit(p)])
    w = np.array([0.0, 1.0])
    for _ in range(50):
        q = 1 / (1 + np.exp(-x @ w))
        h = x.T @ (x * (q * (1 - q))[:, None]) + 1e-6 * np.eye(2)
        w -= np.linalg.solve(h, x.T @ (q - y))
    return float(w[0]), float(w[1])


def calibrated(p: float, cal: dict | None) -> float:
    if not cal:
        return p
    import math
    z = cal["a"] + cal["b"] * math.log(p / (1 - p))
    return 1 / (1 + math.exp(-z))


def load_calibration() -> dict | None:
    try:
        return json.loads(CALIBRATION_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def summary(p, o, y) -> dict:
    import numpy as np
    bins = [(0.0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 1.0)]
    return {"n": len(y), "pred": float(p.mean()), "hit": float(y.mean()), "implied_by_odds": float((1 / o).mean()),
            "brier": float(((p - y) ** 2).mean()), "roi_flat": float((y * o - 1).mean()),
            "by_bin": [{"bin": f"{a:.0%}-{b:.0%}", "n": int(m.sum()), "pred": round(float(p[m].mean()), 3),
                        "hit": round(float(y[m].mean()), 3)} for a, b in bins if (m := (p >= a) & (p < b)).sum()]}


def validate_and_save() -> dict:
    """Ajuste con el 60 % más antiguo de los partidos, prueba con el 40 % más
    reciente; se guarda el ajuste hecho con todo solo si en la prueba mejora."""
    import numpy as np
    rows = sorted(collect_rows())
    if len(rows) < 300:
        return {"n": len(rows), "saved": False}
    d, p, o, y = (np.array(c) for c in zip(*rows))
    cut = d[int(len(d) * 0.6)]
    tr, te = d < cut, d >= cut
    a, b = fit_calibration(p[tr], y[tr])
    p_cal = 1 / (1 + np.exp(-(a + b * _logit(p[te]))))
    raw, cal = summary(p[te], o[te], y[te]), summary(p_cal, o[te], y[te])
    out = {"train_until": str(cut), "n_train": int(tr.sum()), "test_raw": raw, "test_calibrated": cal}
    if cal["brier"] < raw["brier"]:
        a, b = fit_calibration(p, y)
        out["saved"] = {"a": a, "b": b, "n": len(y), "fitted": "todo", "test_brier_raw": raw["brier"],
                        "test_brier_calibrated": cal["brier"], "hit_all": float(y.mean()),
                        "implied_all": float((1 / o).mean()), "roi_flat_all": float((y * o - 1).mean())}
        CALIBRATION_PATH.write_text(json.dumps(out["saved"], indent=2), encoding="utf-8")
    else:
        out["saved"] = False
    return out


if __name__ == "__main__":
    print(json.dumps(validate_and_save(), indent=2))
