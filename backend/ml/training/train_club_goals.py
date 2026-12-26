"""Entrena el modelo de goles y ganador de las ligas con histórico completo
(ml/features/club_model.py) y lo compara con las cuotas de cierre del CSV.

Prueba fuera de muestra: entrena con todo lo anterior a --test-from y mide lo
posterior. Si no empeora frente al modelo guardado, reentrena con todo hasta
--until y guarda. No le gana a la casa: ver el docstring de club_model.

Uso:
    python -m ml.training.train_club_goals [--test-from 2023-07-01] [--until 2026-12-01]
"""
import argparse

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd

from ml.features.club_model import CLUB_FEATURES, CLUB_MODEL_PATH, MIN_HISTORY, ClubState, STATS, club_frame, predict_bundle
from ml.features.poisson_xg import extended_market_probabilities

PARAMS = dict(learning_rate=0.03, num_leaves=15, min_child_samples=200, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.5, reg_lambda=5, verbose=-1, random_state=1)
MAX_TREES = 1500


def build(df: pd.DataFrame) -> pd.DataFrame:
    state, rows = ClubState(), []
    for r in df.itertuples(index=False):
        rows.append(state.features(r.Division, r.home_key, r.away_key, r.MatchDate))
        state.update(r.Division, r.home_key, r.away_key, r.MatchDate,
                     {k: (getattr(r, h), getattr(r, a)) for k, (h, a) in STATS.items()})
    out = pd.concat([df.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    out["result"] = np.where(out.FTHome > out.FTAway, 0, np.where(out.FTHome == out.FTAway, 1, 2))
    return out[out["_history"] >= MIN_HISTORY].reset_index(drop=True)


def fit(data: pd.DataFrame, until: pd.Timestamp) -> dict:
    """Número de árboles elegido con el último año antes de `until`; luego se
    reentrena con todo lo anterior a `until`."""
    data = data[data.MatchDate < until]
    cut = until - pd.Timedelta(days=365)
    tr, va = data[data.MatchDate < cut], data[data.MatchDate >= cut]
    out: dict = {"features": CLUB_FEATURES, "trained_until": str(until.date()), "n": len(data)}
    for name, target, cls, objective in (("result", "result", lgb.LGBMClassifier, "multiclass"),
                                         ("home", "FTHome", lgb.LGBMRegressor, "poisson"),
                                         ("away", "FTAway", lgb.LGBMRegressor, "poisson")):
        probe = cls(objective=objective, n_estimators=MAX_TREES, **PARAMS)
        probe.fit(tr[CLUB_FEATURES], tr[target], eval_set=[(va[CLUB_FEATURES], va[target])],
                  callbacks=[lgb.early_stopping(50, verbose=False)])
        model = cls(objective=objective, n_estimators=max(20, probe.best_iteration_), **PARAMS)
        out[name] = model.fit(data[CLUB_FEATURES], data[target])
    return out


def score(bundle: dict, test: pd.DataFrame) -> dict[str, float]:
    p, lh, la = predict_bundle(bundle, test[CLUB_FEATURES])
    y = test["result"].to_numpy()
    over = np.array([extended_market_probabilities(h, a, classifier_1x2=tuple(q))["OU_2.5_OVER"]
                     for h, a, q in zip(lh, la, p)])
    won = (test.FTHome + test.FTAway > 2.5).to_numpy()
    return {"n": len(test), "1x2": float(-np.log(p[np.arange(len(y)), y]).mean()),
            "ou25": float(-np.log(np.where(won, over, 1 - over)).mean())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-from", default="2023-07-01")
    ap.add_argument("--until", default=str(pd.Timestamp.now().normalize().date()))
    args = ap.parse_args()
    data = build(club_frame())
    start = pd.Timestamp(args.test_from)
    test = data[data.MatchDate >= start]
    s = score(fit(data, start), test)
    print(f"Prueba desde {args.test_from}: {s['n']} partidos, log-loss 1X2 {s['1x2']:.4f}, más/menos 2.5 {s['ou25']:.4f}")
    bundle = fit(data, pd.Timestamp(args.until))
    bundle["holdout"] = {"from": args.test_from, **s}
    joblib.dump(bundle, CLUB_MODEL_PATH)
    print(f"Guardado {CLUB_MODEL_PATH.name}: {bundle['n']} partidos hasta {bundle['trained_until']}")


if __name__ == "__main__":
    main()
