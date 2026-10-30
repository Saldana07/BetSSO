"""Afina y mide el modelo de forma de fútbol con el historial, sin mirar el futuro.

Datos: `Matches.csv` (espejo de football-data, 2000–2026): resultados y cuotas
reales de cierre (promedio de casas y mejor precio) de 1X2 y más/menos 2.5.

  1. Ajuste (2012-07 → 2022-06): se prueban tasas lenta/rápida y la mezcla
     historial/forma; gana la de menor log-loss en 1X2 + más/menos 2.5.
  2. Prueba (2022-07 → fin): con lo elegido, contra la casa:
     - calidad de las probabilidades frente a las de la casa sin margen;
     - apuestas sueltas y combinadas armadas con las MISMAS reglas que el día
       a día (ml/form/combo.py), con la cuota promedio (lo realista) y con la
       mejor cuota (techo optimista).

Los partidos de un mismo día se pronostican todos antes de aprender de
cualquiera de ellos. El resultado va a data/form/football_validation.json y es
lo que muestra el apartado.

Uso: python -m ml.form.backtest [--reusar-ajuste]   (con el flag, solo rehace la prueba)
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ml.features.count_stats import CSV_PATH
from ml.form.combo import Leg, best_combo, candidate_legs
from ml.form.football import FormParams, FormRatings

OUT = Path(__file__).resolve().parents[2] / "data" / "form" / "football_validation.json"
TUNE = ("2012-07-01", "2022-07-01")
TEST_FROM = "2022-07-01"
SLOW = (0.01, 0.02, 0.04)
FAST = (0.06, 0.10, 0.16)
MIXES = (0.0, 0.25, 0.5, 0.75, 1.0)

_K = np.arange(11)
_LOGFACT = np.array([math.lgamma(k + 1) for k in _K])


def quick_probs(lh: float, la: float) -> tuple[float, float, float, float]:
    """(local, empate, visitante, más de 2.5) de Poisson; rápido para el ajuste."""
    ph = np.exp(_K * math.log(lh) - lh - _LOGFACT)
    pa = np.exp(_K * math.log(la) - la - _LOGFACT)
    m = np.outer(ph, pa)
    m /= m.sum()
    home = float(np.tril(m, -1).sum())
    draw = float(np.trace(m))
    under = float(m[0, 0] + m[0, 1] + m[1, 0] + m[0, 2] + m[2, 0] + m[1, 1])
    return home, draw, 1 - home - draw, 1 - under


def country(division: str) -> str:
    """Equipo = (país, nombre): así sigue siendo el mismo al subir o bajar."""
    return "E" if division == "EC" else re.sub(r"\d+$", "", division)


def load() -> pd.DataFrame:
    cols = ["Division", "MatchDate", "HomeTeam", "AwayTeam", "FTHome", "FTAway",
            "OddHome", "OddDraw", "OddAway", "MaxHome", "MaxDraw", "MaxAway",
            "Over25", "Under25", "MaxOver25", "MaxUnder25"]
    df = pd.read_csv(CSV_PATH, low_memory=False, usecols=cols)
    df = df.dropna(subset=["FTHome", "FTAway"])
    df["MatchDate"] = pd.to_datetime(df["MatchDate"])
    return df.sort_values(["MatchDate", "Division"], kind="stable").reset_index(drop=True)


def replay(df: pd.DataFrame, params: FormParams, mixes, since: str, until: str | None = None):
    """Recorre todo; para los partidos del periodo devuelve (fila, {mezcla: probs})."""
    ratings = FormRatings(params)
    start, end = pd.Timestamp(since), pd.Timestamp(until) if until else None
    out = []
    for day, games in df.groupby("MatchDate", sort=True):
        rows = list(games.itertuples(index=False))
        if day >= start and (end is None or day < end):
            for m in rows:
                c = country(m.Division)
                home, away = (c, m.HomeTeam), (c, m.AwayTeam)
                if not (ratings.known(home) and ratings.known(away)):
                    continue
                probs = {}
                for mix in mixes:
                    ratings.p = FormParams(params.slow, params.fast, mix, params.league_rate)
                    probs[mix] = quick_probs(*ratings.expected_goals(m.Division, home, away))
                ratings.p = params
                out.append((m, probs))
        for m in rows:
            c = country(m.Division)
            ratings.update(m.Division, (c, m.HomeTeam), (c, m.AwayTeam), int(m.FTHome), int(m.FTAway))
    return out


def _outcome(m) -> int:
    return 0 if m.FTHome > m.FTAway else 1 if m.FTHome == m.FTAway else 2


def log_losses(rows, mix) -> tuple[float, float, int, int]:
    """Log-loss de 1X2 y de más/menos 2.5 (cada uno sobre sus partidos)."""
    l1, l2, n1, n2 = 0.0, 0.0, 0, 0
    for m, probs in rows:
        h, d, a, over = probs[mix]
        p = (h, d, a)[_outcome(m)]
        l1 -= math.log(max(p, 1e-9))
        n1 += 1
        if not math.isnan(m.Over25):
            went_over = m.FTHome + m.FTAway > 2.5
            l2 -= math.log(max(over if went_over else 1 - over, 1e-9))
            n2 += 1
    return l1 / max(n1, 1), l2 / max(n2, 1), n1, n2


def market_log_losses(rows) -> dict:
    """La casa sin margen (cuota promedio de cierre normalizada) sobre los mismos partidos."""
    l1 = l2 = m1 = m2 = 0.0
    n1 = n2 = 0
    for m, probs in rows:
        if not any(math.isnan(x) for x in (m.OddHome, m.OddDraw, m.OddAway)):
            inv = np.array([1 / m.OddHome, 1 / m.OddDraw, 1 / m.OddAway])
            fair = inv / inv.sum()
            k = _outcome(m)
            l1 -= math.log(fair[k])
            p_model = probs[next(iter(probs))][k]
            m1 -= math.log(max(p_model, 1e-9))
            n1 += 1
        if not math.isnan(m.Over25) and not math.isnan(m.Under25):
            inv = np.array([1 / m.Over25, 1 / m.Under25])
            fair = inv / inv.sum()
            went_over = m.FTHome + m.FTAway > 2.5
            l2 -= math.log(fair[0] if went_over else fair[1])
            over = probs[next(iter(probs))][3]
            m2 -= math.log(max(over if went_over else 1 - over, 1e-9))
            n2 += 1
    return {"1x2": {"model": m1 / n1, "market": l1 / n1, "n": n1},
            "ou25": {"model": m2 / n2, "market": l2 / n2, "n": n2}}


def legs_for(m, probs, best_price: bool) -> list[Leg]:
    h, d, a, over = probs
    o = (m.MaxHome, m.MaxDraw, m.MaxAway, m.MaxOver25, m.MaxUnder25) if best_price else \
        (m.OddHome, m.OddDraw, m.OddAway, m.Over25, m.Under25)
    total = m.FTHome + m.FTAway
    k = _outcome(m)
    raw = [("1X2", "HOME", o[0], h, k == 0), ("1X2", "DRAW", o[1], d, k == 1), ("1X2", "AWAY", o[2], a, k == 2),
           ("OU_2.5", "OVER", o[3], over, total > 2.5), ("OU_2.5", "UNDER", o[4], 1 - over, total < 2.5)]
    event = (m.MatchDate, m.Division, m.HomeTeam)
    return [Leg(event, mk, sel, "casa", float(odds), p, {"won": won})
            for mk, sel, odds, p, won in raw if not math.isnan(odds) and odds > 1]


def betting(rows, mix, best_price: bool) -> dict:
    singles, combos = [], []
    by_day: dict = {}
    for m, probs in rows:
        by_day.setdefault(m.MatchDate, []).extend(legs_for(m, probs[mix], best_price))
    for legs in by_day.values():
        for leg in candidate_legs(legs):
            singles.append(leg.odds - 1 if leg.info["won"] else -1.0)
        c = best_combo(legs)
        if c is not None:
            won = all(l.info["won"] for l in c.legs)
            combos.append((c.odds - 1 if won else -1.0, c.odds, c.prob, len(c.legs)))

    def summary(profits):
        if not profits:
            return {"n": 0}
        arr = np.array(profits)
        se = arr.std(ddof=1) / math.sqrt(len(arr)) if len(arr) > 1 else float("nan")
        return {"n": len(arr), "won": int((arr > 0).sum()), "roi": float(arr.mean()),
                "t": float(arr.mean() / se) if se and not math.isnan(se) else None}

    out = {"singles": summary(singles), "combos": summary([c[0] for c in combos])}
    if combos:
        out["combos"]["avg_odds"] = float(np.mean([c[1] for c in combos]))
        out["combos"]["avg_prob"] = float(np.mean([c[2] for c in combos]))
    return out


def main() -> None:
    import sys
    df = load()
    print(f"{len(df)} partidos en el archivo")
    if "--reusar-ajuste" in sys.argv:
        old = json.loads(OUT.read_text(encoding="utf-8"))
        tuning = old["tuning_top"]
    else:
        tuning = _tune(df)
    best = min(tuning, key=lambda r: r["logloss_1x2"] + r["logloss_ou25"])
    params = FormParams(best["slow"], best["fast"], best["mix"])
    print("elegido:", params)
    _test(df, params, best, tuning)


def _tune(df: pd.DataFrame) -> list[dict]:
    tuning = []
    for slow in SLOW:
        for fast in FAST:
            rows = replay(df, FormParams(slow, fast), MIXES, *TUNE)
            for mix in MIXES:
                l1, l2, n1, _ = log_losses(rows, mix)
                tuning.append({"slow": slow, "fast": fast, "mix": mix, "logloss_1x2": l1, "logloss_ou25": l2, "n": n1})
                print(f"lenta {slow:.2f} rápida {fast:.2f} mezcla {mix:.2f}: 1X2 {l1:.4f}  2.5 {l2:.4f}  ({n1})")
    return tuning


def _test(df: pd.DataFrame, params: FormParams, best: dict, tuning: list[dict]) -> None:
    test_mixes = tuple(sorted({0.0, best["mix"], 1.0}))
    rows = replay(df, params, test_mixes, TEST_FROM)
    ref = {mix: log_losses(rows, mix)[:2] for mix in test_mixes}
    market = market_log_losses([(m, {best["mix"]: p[best["mix"]]}) for m, p in rows])
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "params": params.as_dict(),
        "tune_period": list(TUNE),
        "test_from": TEST_FROM,
        "test_to": str(df["MatchDate"].max().date()),
        "n_test_matches": len(rows),
        "quality": market,
        "by_mix": {str(mix): {"logloss_1x2": v[0], "logloss_ou25": v[1]} for mix, v in ref.items()},
        "average_odds": betting(rows, best["mix"], best_price=False),
        "best_odds": betting(rows, best["mix"], best_price=True),
        "tuning_top": sorted(tuning, key=lambda r: r["logloss_1x2"] + r["logloss_ou25"])[:5],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("params", "quality", "by_mix", "average_odds", "best_odds")}, indent=2))


if __name__ == "__main__":
    main()
