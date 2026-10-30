"""NBA: líneas de jugadores según su actualidad.

Por jugador y estadística, con SOLO sus partidos anteriores:

    proyección = media larga + mezcla · (media de los últimos partidos − media larga)

(medias exponenciales por partido jugado). La media larga es su historial; la
corta, la racha. Vidas medias y mezcla se eligen con 2022-23 y 2023-24 (error
contra lo que hizo de verdad). La probabilidad de superar la línea sale de una
binomial negativa con la dispersión medida por estadística.

Prueba que decide: las líneas REALES de cierre de DraftKings (playoffs 2026 y
lo que va de 2026-27), contra su precio sin margen, y las apuestas sueltas y
combinadas con las reglas de ml/form/combo.py.

Uso: python -m ml.form.nba_players
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ml.form.combo import Leg, best_combo, candidate_legs
from ml.nba.player_sources import ALL_STATS, COMBOS
from ml.nba.props import fit_alpha, load_player_frame, prob

OUT = Path(__file__).resolve().parents[2] / "data" / "form" / "nba_validation.json"
TUNE_SEASONS = ("2022-23", "2023-24")
HL_FAST = (2.0, 3.0, 5.0)
HL_SLOW = (15.0, 30.0, 60.0)
MIXES = (0.0, 0.25, 0.5, 0.75, 1.0)


@dataclass(frozen=True)
class PlayerFormParams:
    hl_fast: float = 3.0
    hl_slow: float = 30.0
    mix: float = 0.5
    min_games: int = 10


def stat_values(df: pd.DataFrame, stat: str) -> pd.Series:
    return sum(df[s.lower()] for s in COMBOS.get(stat, (stat,))).astype(float)


def _ewm(df: pd.DataFrame, col: pd.Series, hl: float, shift: bool) -> pd.Series:
    g = col.groupby(df["player_id"], sort=False)
    return g.transform(lambda s: s.ewm(halflife=hl).mean().shift() if shift else s.ewm(halflife=hl).mean())


def add_form(df: pd.DataFrame, p: PlayerFormParams, shift: bool = True) -> pd.DataFrame:
    """mu_<stat> por fila: proyección ANTES de ese partido (shift=True) o, con
    shift=False, después de él (para el próximo partido del jugador)."""
    out = df.copy()
    out["n_prev"] = out.groupby("player_id", sort=False).cumcount() + (0 if shift else 1)
    for stat in ALL_STATS:
        y = stat_values(out, stat)
        out[stat.lower()] = y if stat in COMBOS else out[stat.lower()]
        fast, slow = _ewm(out, y, p.hl_fast, shift), _ewm(out, y, p.hl_slow, shift)
        mu = slow + p.mix * (fast - slow)
        out[f"mu_{stat.lower()}"] = mu.where(out["n_prev"] >= p.min_games)
    return out


def tune(df: pd.DataFrame) -> tuple[PlayerFormParams, list[dict]]:
    """Error cuadrático relativo (por estadística, sobre su varianza) en las temporadas de ajuste."""
    mask = df["season"].isin(TUNE_SEASONS)
    n_prev = df.groupby("player_id", sort=False).cumcount()
    ok = mask & (n_prev >= 10)
    ys = {s: stat_values(df, s) for s in ALL_STATS}
    fast = {(s, hl): _ewm(df, ys[s], hl, True) for s in ALL_STATS for hl in HL_FAST}
    slow = {(s, hl): _ewm(df, ys[s], hl, True) for s in ALL_STATS for hl in HL_SLOW}
    results = []
    for hf in HL_FAST:
        for hs in HL_SLOW:
            for mix in MIXES:
                err = 0.0
                for s in ALL_STATS:
                    mu = slow[(s, hs)] + mix * (fast[(s, hf)] - slow[(s, hs)])
                    y = ys[s][ok]
                    err += float(np.nanmean((y - mu[ok]) ** 2) / np.nanvar(y))
                results.append({"hl_fast": hf, "hl_slow": hs, "mix": mix, "rel_mse": err / len(ALL_STATS)})
    best = min(results, key=lambda r: r["rel_mse"])
    return PlayerFormParams(best["hl_fast"], best["hl_slow"], best["mix"]), results


def alphas(f: pd.DataFrame) -> dict[str, float]:
    ok = f["season"].isin(TUNE_SEASONS)
    return {s: fit_alpha(f.loc[ok, s.lower()].to_numpy(float), f.loc[ok, f"mu_{s.lower()}"].to_numpy(float))
            for s in ALL_STATS}


def closing_lines(db: Session) -> pd.DataFrame:
    """Cierres de DraftKings con los dos lados (las líneas principales)."""
    from app.models import NbaPropOdds
    rows = db.execute(select(NbaPropOdds.game_id, NbaPropOdds.player_id, NbaPropOdds.stat, NbaPropOdds.line,
                             NbaPropOdds.side, NbaPropOdds.odds_value)
                      .where(NbaPropOdds.bookmaker == "DraftKings", NbaPropOdds.snapshot == "CLOSE",
                             NbaPropOdds.player_id.isnot(None))).all()
    d = pd.DataFrame(rows, columns=["game_id", "player_id", "stat", "line", "side", "odds"])
    d["line"], d["odds"] = d["line"].astype(float), d["odds"].astype(float)
    w = d.pivot_table(index=["game_id", "player_id", "stat", "line"], columns="side", values="odds", aggfunc="max")
    return w.dropna(subset=["OVER", "UNDER"]).reset_index() if {"OVER", "UNDER"} <= set(w.columns) else w.iloc[0:0]


def market_test(f: pd.DataFrame, lines: pd.DataFrame, al: dict) -> dict:
    keyed = f.set_index(["game_id", "player_id"])
    rows, legs_by_day = [], {}
    for r in lines.itertuples(index=False):
        if (r.game_id, r.player_id) not in keyed.index:
            continue      # no jugó: la casa la anula
        g = keyed.loc[(r.game_id, r.player_id)]
        mu = g[f"mu_{r.stat.lower()}"]
        if not np.isfinite(mu):
            continue
        actual = float(g[r.stat.lower()])
        p_over = prob(float(mu), r.line, "OVER", al[r.stat])
        if not np.isfinite(p_over):
            continue
        inv_o, inv_u = 1 / r.OVER, 1 / r.UNDER
        fair_over = inv_o / (inv_o + inv_u)
        over_won = actual > r.line
        rows.append((p_over, fair_over, over_won))
        day = g["game_date"]
        for side, odds, p, won in (("OVER", r.OVER, p_over, over_won), ("UNDER", r.UNDER, 1 - p_over, not over_won)):
            legs_by_day.setdefault(day, []).append(
                Leg(r.game_id, f"{r.player_id}_{r.stat}_{r.line}", side, "DraftKings", float(odds), float(p), {"won": won}))
    if not rows:
        return {"n_lines": 0}
    a = np.array(rows, dtype=float)
    eps = 1e-9

    def ll(p):
        return float(-np.mean(np.where(a[:, 2] == 1, np.log(np.clip(p, eps, 1)), np.log(np.clip(1 - p, eps, 1)))))

    singles, combos, combo_probs = [], [], []
    for legs in legs_by_day.values():
        singles += [l.odds - 1 if l.info["won"] else -1.0 for l in candidate_legs(legs)]
        c = best_combo(legs)
        if c is not None:
            combos.append(c.odds - 1 if all(l.info["won"] for l in c.legs) else -1.0)
            combo_probs.append(c.prob)

    def summary(x):
        if not x:
            return {"n": 0}
        x = np.array(x)
        se = x.std(ddof=1) / math.sqrt(len(x)) if len(x) > 1 else float("nan")
        return {"n": len(x), "won": int((x > 0).sum()), "roi": float(x.mean()),
                "t": float(x.mean() / se) if se and np.isfinite(se) else None}

    out = {"n_lines": len(a), "logloss_model": ll(a[:, 0]), "logloss_market": ll(a[:, 1]),
           "singles": summary(singles), "combos": summary(combos), "days": len(legs_by_day)}
    if combo_probs:
        out["combos"]["avg_prob"] = float(np.mean(combo_probs))
    return out


def main() -> None:
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        df = load_player_frame(db)
        print(f"{len(df)} partidos de jugadores")
        params, grid = tune(df)
        print("elegido:", params)
        f = add_form(df, params)
        al = alphas(f)
        test = market_test(f, closing_lines(db), al)
    finally:
        db.close()
    result = {"generated_at": datetime.now(timezone.utc).isoformat(), "params": asdict(params), "alphas": al,
              "tune_seasons": list(TUNE_SEASONS), "closing_test": test,
              "tuning_top": sorted(grid, key=lambda r: r["rel_mse"])[:5],
              "by_mix": {str(m): min(r["rel_mse"] for r in grid if r["mix"] == m) for m in MIXES}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("params", "closing_test", "by_mix")}, indent=2, default=float))


if __name__ == "__main__":
    main()
