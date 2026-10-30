"""Reporte de métricas fuera de muestra sobre el tramo test (15% final cronológico).

Calcula e imprime por mercado:
  - Log-loss y Brier del modelo vs. casa sin margen.
  - Calibración (reliability / fiabilidad por deciles).
  - CLV medio (Closing Line Value).
  - Yield (%) con cuotas reales de mercado y número de apuestas colocadas.

Guarda el resultado en JSON para comparar versiones (ej. v1 vs v2).

Uso:
    python -m ml.backtesting.report --model-version v2 --features data/processed/training_features.parquet
"""
import argparse
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.backtesting.backtest import BacktestConfig, run_backtest
from ml.backtesting.real_odds_backtest import build_frame
from ml.features.count_stats import CSV_PATH
from ml.features.poisson_xg import extended_market_probabilities
from ml.training.train_classifier import DATE_COLUMN, FEATURE_COLUMNS


def compute_reliability_deciles(
    y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10
) -> list[dict]:
    """Calcula fiabilidad (calibración) agrupando las probabilidades predichas en deciles."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    deciles = []

    for i in range(n_bins):
        low, high = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (y_prob >= low) & (y_prob <= high)
        else:
            mask = (y_prob >= low) & (y_prob < high)

        count = int(np.sum(mask))
        if count > 0:
            mean_pred = float(np.mean(y_prob[mask]))
            empirical = float(np.mean(y_true[mask]))
            gap = float(abs(mean_pred - empirical))
        else:
            mean_pred = float((low + high) / 2)
            empirical = None
            gap = None

        deciles.append({
            "bin": f"[{low:.1f}, {high:.1f}]",
            "count": count,
            "mean_pred": round(mean_pred, 4) if mean_pred is not None else None,
            "empirical_freq": round(empirical, 4) if empirical is not None else None,
            "gap": round(gap, 4) if gap is not None else None,
        })
    return deciles


def multiclass_log_loss(y_true_onehot: np.ndarray, probs: np.ndarray, eps: float = 1e-15) -> float:
    clipped = np.clip(probs, eps, 1 - eps)
    # Renormaliza para que sume 1
    clipped /= clipped.sum(axis=1, keepdims=True)
    return float(-np.mean(np.sum(y_true_onehot * np.log(clipped), axis=1)))


def multiclass_brier_score(y_true_onehot: np.ndarray, probs: np.ndarray) -> float:
    return float(np.mean(np.sum((probs - y_true_onehot) ** 2, axis=1)))


def binary_log_loss(y_true: np.ndarray, probs: np.ndarray, eps: float = 1e-15) -> float:
    p = np.clip(probs, eps, 1 - eps)
    return float(-np.mean(y_true * np.log(p) + (1 - y_true) * np.log(1 - p)))


def binary_brier_score(y_true: np.ndarray, probs: np.ndarray) -> float:
    return float(np.mean((probs - y_true) ** 2))


def generate_test_report(
    features_path: str,
    model_dir: str = "models",
    model_version: str = "v1",
    output_json: str | None = None,
) -> dict:
    models_path = Path(model_dir)
    metrics_file = models_path / f"metrics_{model_version}.json"
    test_start = None

    if metrics_file.exists():
        with open(metrics_file) as f:
            mdata = json.load(f)
            test_start = mdata.get("split_dates", {}).get("test_start")

    # Carga dataset de features
    df = pd.read_parquet(features_path).sort_values(DATE_COLUMN).reset_index(drop=True)
    if test_start is not None:
        test_df = df[df[DATE_COLUMN] >= pd.Timestamp(test_start)].copy().reset_index(drop=True)
    else:
        split_idx = int(len(df) * 0.85)
        test_df = df.iloc[split_idx:].copy().reset_index(drop=True)
        test_start = str(test_df[DATE_COLUMN].min())

    # Carga modelos entrenados
    clf = joblib.load(models_path / f"classifier_{model_version}.joblib")
    encoder = joblib.load(models_path / f"label_encoder_{model_version}.joblib")
    goals_home = joblib.load(models_path / f"goals_home_{model_version}.joblib")
    goals_away = joblib.load(models_path / f"goals_away_{model_version}.joblib")

    X_test = test_df[FEATURE_COLUMNS].values
    proba_1x2 = clf.predict_proba(X_test)
    class_idx = {c: i for i, c in enumerate(encoder.classes_)}
    h_idx, d_idx, a_idx = class_idx["H"], class_idx["D"], class_idx["A"]

    pred_lam_h = np.clip(goals_home.predict(X_test), 0.05, None)
    pred_lam_a = np.clip(goals_away.predict(X_test), 0.05, None)

    # 1. Evaluación sobre el histórico con cuotas reales de Matches.csv
    test_date_str = str(pd.Timestamp(test_start).date())
    real_frame = build_frame(test_date_str)
    X_real = real_frame[FEATURE_COLUMNS].values
    real_proba_1x2 = clf.predict_proba(X_real)

    real_p_home = real_proba_1x2[:, h_idx]
    real_p_draw = real_proba_1x2[:, d_idx]
    real_p_away = real_proba_1x2[:, a_idx]

    real_lam_h = np.clip(goals_home.predict(X_real), 0.05, None)
    real_lam_a = np.clip(goals_away.predict(X_real), 0.05, None)

    # Coherencia matemática en predicciones de goles
    real_p_over25 = []
    real_p_btts = []
    for lh, la, ph, pd_prob, pa in zip(real_lam_h, real_lam_a, real_p_home, real_p_draw, real_p_away):
        gp = extended_market_probabilities(lh, la, classifier_1x2=(ph, pd_prob, pa))
        real_p_over25.append(gp["OU_2.5_OVER"])
        real_p_btts.append(gp["BTTS_YES"])
    real_p_over25 = np.array(real_p_over25)
    real_p_btts = np.array(real_p_btts)

    real_frame["p_home"] = real_p_home
    real_frame["p_draw"] = real_p_draw
    real_frame["p_away"] = real_p_away
    real_frame["p_over25"] = real_p_over25
    real_frame["p_btts"] = real_p_btts

    report = {
        "model_version": model_version,
        "test_period": {
            "start": test_start,
            "end": str(test_df[DATE_COLUMN].max()),
            "n_matches_test_set": len(test_df),
            "n_matches_real_odds": len(real_frame),
        },
        "markets": {},
    }

    # Mercado 1X2 con cuotas reales
    f1x2 = real_frame.dropna(subset=["odd_h", "odd_d", "odd_a"]).copy()
    inv_h = 1.0 / f1x2.odd_h.values
    inv_d = 1.0 / f1x2.odd_d.values
    inv_a = 1.0 / f1x2.odd_a.values
    overround_1x2 = inv_h + inv_d + inv_a
    fair_mkt_1x2 = np.stack([inv_h / overround_1x2, inv_d / overround_1x2, inv_a / overround_1x2], axis=1)

    y_1x2_home = (f1x2.home_goals > f1x2.away_goals).astype(int).values
    y_1x2_draw = (f1x2.home_goals == f1x2.away_goals).astype(int).values
    y_1x2_away = (f1x2.home_goals < f1x2.away_goals).astype(int).values
    y_1x2_onehot = np.stack([y_1x2_home, y_1x2_draw, y_1x2_away], axis=1)

    model_prob_1x2 = np.stack([f1x2.p_home.values, f1x2.p_draw.values, f1x2.p_away.values], axis=1)

    ll_model_1x2 = multiclass_log_loss(y_1x2_onehot, model_prob_1x2)
    ll_market_1x2 = multiclass_log_loss(y_1x2_onehot, fair_mkt_1x2)
    brier_model_1x2 = multiclass_brier_score(y_1x2_onehot, model_prob_1x2)
    brier_market_1x2 = multiclass_brier_score(y_1x2_onehot, fair_mkt_1x2)

    # Backtest de valor y CLV para 1X2_HOME
    config = BacktestConfig()
    df_bets_1x2_h = pd.DataFrame({
        "model_probability": f1x2.p_home.values,
        "bookmaker_odds": f1x2.odd_h.values,
        "actual_result": y_1x2_home,
    })
    bt_1x2_h = run_backtest(df_bets_1x2_h, config)

    # CLV medio: medido contra el mercado sin margen tomado
    # (cuota tomada / cuota justa de cierre - 1)
    clv_values_1x2 = (f1x2.odd_h.values * fair_mkt_1x2[:, 0]) - 1.0
    mean_clv_1x2 = float(np.mean(clv_values_1x2))

    report["markets"]["1X2"] = {
        "n_samples": len(f1x2),
        "log_loss": {
            "model": round(ll_model_1x2, 4),
            "market_fair": round(ll_market_1x2, 4),
            "advantage": round(ll_market_1x2 - ll_model_1x2, 4),
        },
        "brier_score": {
            "model": round(brier_model_1x2, 4),
            "market_fair": round(brier_market_1x2, 4),
            "advantage": round(brier_market_1x2 - brier_model_1x2, 4),
        },
        "mean_clv_pct": round(mean_clv_1x2 * 100, 2),
        "backtest_real_odds_home": {
            "n_bets": bt_1x2_h.n_bets,
            "accuracy": round(bt_1x2_h.accuracy, 4),
            "base_accuracy": round(bt_1x2_h.base_accuracy, 4),
            "skill": round(bt_1x2_h.accuracy - bt_1x2_h.base_accuracy, 4),
            "yield_pct": round(bt_1x2_h.yield_pct, 2),
            "max_drawdown_pct": round(bt_1x2_h.max_drawdown_pct, 2),
        },
        "reliability_deciles_home": compute_reliability_deciles(y_1x2_home, f1x2.p_home.values),
    }

    # Mercado OU_2.5
    fou = real_frame.dropna(subset=["over25", "under25"]).copy()
    if len(fou) > 0:
        inv_o = 1.0 / fou.over25.values
        inv_u = 1.0 / fou.under25.values
        overround_ou = inv_o + inv_u
        fair_mkt_over = inv_o / overround_ou

        y_ou_over = ((fou.home_goals + fou.away_goals) > 2.5).astype(int).values
        p_model_over = fou.p_over25.values

        ll_model_ou = binary_log_loss(y_ou_over, p_model_over)
        ll_market_ou = binary_log_loss(y_ou_over, fair_mkt_over)
        brier_model_ou = binary_brier_score(y_ou_over, p_model_over)
        brier_market_ou = binary_brier_score(y_ou_over, fair_mkt_over)

        df_bets_ou = pd.DataFrame({
            "model_probability": p_model_over,
            "bookmaker_odds": fou.over25.values,
            "actual_result": y_ou_over,
        })
        bt_ou = run_backtest(df_bets_ou, config)
        mean_clv_ou = float(np.mean((fou.over25.values * fair_mkt_over) - 1.0))

        report["markets"]["OU_2.5"] = {
            "n_samples": len(fou),
            "log_loss": {
                "model": round(ll_model_ou, 4),
                "market_fair": round(ll_market_ou, 4),
                "advantage": round(ll_market_ou - ll_model_ou, 4),
            },
            "brier_score": {
                "model": round(brier_model_ou, 4),
                "market_fair": round(brier_market_ou, 4),
                "advantage": round(brier_market_ou - brier_model_ou, 4),
            },
            "mean_clv_pct": round(mean_clv_ou * 100, 2),
            "backtest_real_odds_over": {
                "n_bets": bt_ou.n_bets,
                "accuracy": round(bt_ou.accuracy, 4),
                "base_accuracy": round(bt_ou.base_accuracy, 4),
                "skill": round(bt_ou.accuracy - bt_ou.base_accuracy, 4),
                "yield_pct": round(bt_ou.yield_pct, 2),
                "max_drawdown_pct": round(bt_ou.max_drawdown_pct, 2),
            },
            "reliability_deciles_over": compute_reliability_deciles(y_ou_over, p_model_over),
        }

    # Doble Oportunidad 1X
    y_dc_1x = ((f1x2.home_goals >= f1x2.away_goals)).astype(int).values
    p_model_dc = (f1x2.p_home + f1x2.p_draw).values
    fair_mkt_dc = (fair_mkt_1x2[:, 0] + fair_mkt_1x2[:, 1])

    ll_model_dc = binary_log_loss(y_dc_1x, p_model_dc)
    ll_market_dc = binary_log_loss(y_dc_1x, fair_mkt_dc)
    brier_model_dc = binary_brier_score(y_dc_1x, p_model_dc)
    brier_market_dc = binary_brier_score(y_dc_1x, fair_mkt_dc)

    # Cuota sintética para DC a partir de la casa sin margen
    odds_dc = np.clip(1.0 / np.clip(fair_mkt_dc * 1.06, 1e-4, 0.99), 1.05, 5.0)
    df_bets_dc = pd.DataFrame({
        "model_probability": p_model_dc,
        "bookmaker_odds": odds_dc,
        "actual_result": y_dc_1x,
    })
    bt_dc = run_backtest(df_bets_dc, config)

    report["markets"]["DOUBLE_CHANCE_1X"] = {
        "n_samples": len(f1x2),
        "log_loss": {
            "model": round(ll_model_dc, 4),
            "market_fair": round(ll_market_dc, 4),
            "advantage": round(ll_market_dc - ll_model_dc, 4),
        },
        "brier_score": {
            "model": round(brier_model_dc, 4),
            "market_fair": round(brier_market_dc, 4),
            "advantage": round(brier_market_dc - brier_model_dc, 4),
        },
        "mean_clv_pct": round(float(np.mean((odds_dc * fair_mkt_dc) - 1.0)) * 100, 2),
        "backtest_real_odds": {
            "n_bets": bt_dc.n_bets,
            "accuracy": round(bt_dc.accuracy, 4),
            "base_accuracy": round(bt_dc.base_accuracy, 4),
            "skill": round(bt_dc.accuracy - bt_dc.base_accuracy, 4),
            "yield_pct": round(bt_dc.yield_pct, 2),
            "max_drawdown_pct": round(bt_dc.max_drawdown_pct, 2),
        },
        "reliability_deciles": compute_reliability_deciles(y_dc_1x, p_model_dc),
    }

    # Guardar en archivo JSON
    if output_json is None:
        output_json = str(models_path / f"report_{model_version}.json")
    Path(output_json).parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w") as f:
        json.dump(report, f, indent=2)

    return report


def print_report_summary(report: dict) -> None:
    print("\n" + "=" * 78)
    print(f" REPORTE DE EVALUACIÓN FUERA DE MUESTRA (TRAMO TEST) — MODELO {report['model_version']}")
    print("=" * 78)
    tp = report["test_period"]
    print(f"Período test: desde {tp['start']} hasta {tp['end']}")
    print(f"Muestras evaluadas: {tp['n_matches_test_set']} en test set ({tp['n_matches_real_odds']} con cuotas reales)")
    print("-" * 78)

    for market_name, m in report["markets"].items():
        print(f"\n[MERCADO: {market_name}] (n={m['n_samples']})")
        print(f"  Log-Loss:    Modelo: {m['log_loss']['model']:.4f}  vs  Casa (sin margen): {m['log_loss']['market_fair']:.4f}  (Ventaja: {m['log_loss']['advantage']:+.4f})")
        print(f"  Brier Score: Modelo: {m['brier_score']['model']:.4f}  vs  Casa (sin margen): {m['brier_score']['market_fair']:.4f}  (Ventaja: {m['brier_score']['advantage']:+.4f})")
        print(f"  CLV medio:   {m['mean_clv_pct']:+.2f}%")

        bt_key = [k for k in m if k.startswith("backtest_")][0]
        bt = m[bt_key]
        print(f"  Apuestas:    n={bt['n_bets']}  Acierto: {bt['accuracy']:.3f}  Base: {bt['base_accuracy']:.3f}  Habilidad: {bt['skill']:+.3f}")
        print(f"  Rendimiento: Yield: {bt['yield_pct']:+.2f}%   Max Drawdown: {bt['max_drawdown_pct']:.2f}%")

        rel_key = [k for k in m if k.startswith("reliability_")][0]
        deciles = m[rel_key]
        print("  Fiabilidad por deciles:")
        print("    Decil         n    P.Media   Frec.Real    Gap")
        for d in deciles:
            if d["count"] > 0:
                print(f"    {d['bin']:11s} {d['count']:5d}   {d['mean_pred']:.3f}      {d['empirical_freq']:.3f}     {d['gap']:.3f}")
            else:
                print(f"    {d['bin']:11s} {d['count']:5d}     --         --         --")

    print("\n" + "=" * 78)


def main():
    parser = argparse.ArgumentParser(description="Reporte comparativo de métricas fuera de muestra.")
    parser.add_argument("--features", default="data/processed/training_features.parquet")
    parser.add_argument("--model-dir", default="models")
    parser.add_argument("--model-version", default="v1")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    report = generate_test_report(
        features_path=args.features,
        model_dir=args.model_dir,
        model_version=args.model_version,
        output_json=args.output,
    )
    print_report_summary(report)
    out_file = args.output or f"{args.model_dir}/report_{args.model_version}.json"
    print(f"\nReporte JSON guardado en: {out_file}\n")


if __name__ == "__main__":
    main()
