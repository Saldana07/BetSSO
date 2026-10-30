"""Entrenamiento del modelo de clasificación 1X2 con XGBoost + calibración.

Uso típico:
    python -m ml.training.train_classifier --features data/features.parquet

El dataset de entrada debe tener, como mínimo, las columnas de features
(Elo, Poisson/xG, forma ponderada) más la columna objetivo `result`
('H','D','A') y una columna `match_date` para el split temporal.
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.metrics import accuracy_score, log_loss
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import LabelEncoder
from xgboost import XGBClassifier

FEATURE_COLUMNS = [
    "elo_diff",
    "home_win_prob_elo",
    "poisson_home_win_prob",
    "poisson_draw_prob",
    "poisson_away_win_prob",
    "home_weighted_points_pct",
    "away_weighted_points_pct",
    "form_points_pct_diff",
    "form_xg_diff_delta",
    # home/away_injuries_impact quedan fuera: el plan gratuito de la API no da
    # lesiones y eran 0 en el 100% del dataset. Un árbol nunca parte por una
    # constante, así que no metían ruido, pero tampoco aportaban nada. Se
    # reincorporan cuando haya datos reales (features() ya las calcula).
    "home_rest_days",
    "away_rest_days",
    "rest_days_diff",
]
TARGET_COLUMN = "result"
DATE_COLUMN = "match_date"


TRAIN_SPLIT = 0.70
CALIBRATION_SPLIT = 0.15
TEST_SPLIT = 0.15


def load_dataset(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df = df.sort_values(DATE_COLUMN).reset_index(drop=True)
    return df


def time_series_cv_train(
    df: pd.DataFrame, n_splits: int = 5
) -> tuple[XGBClassifier, LabelEncoder, dict]:
    """Usa validación temporal (TimeSeriesSplit) sobre el tramo train ÚNICAMENTE
    para elegir `n_estimators` óptimo (promedio de best_iteration de los folds).
    Luego reentrena el modelo final con TODO el tramo train. NUNCA devuelve
    el modelo del último fold.
    """
    X = df[FEATURE_COLUMNS].values
    encoder = LabelEncoder()
    y = encoder.fit_transform(df[TARGET_COLUMN].values)

    tscv = TimeSeriesSplit(n_splits=n_splits)
    fold_metrics = []
    best_iterations = []

    for fold, (train_idx, val_idx) in enumerate(tscv.split(X)):
        X_train, X_val = X[train_idx], X[val_idx]
        y_train, y_val = y[train_idx], y[val_idx]

        fold_model = XGBClassifier(
            n_estimators=300,
            max_depth=4,               # profundidad baja: reduce sobreajuste en datos ruidosos
            learning_rate=0.03,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.5,
            reg_lambda=1.5,
            objective="multi:softprob",
            num_class=3,
            eval_metric="mlogloss",
            early_stopping_rounds=30,
            random_state=42,
        )
        fold_model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)

        best_it = getattr(fold_model, "best_iteration", None)
        if best_it is not None:
            n_trees = best_it + 1
        else:
            n_trees = 300
        best_iterations.append(n_trees)

        preds_proba = fold_model.predict_proba(X_val)
        preds = np.argmax(preds_proba, axis=1)

        fold_metrics.append({
            "fold": fold,
            "accuracy": float(accuracy_score(y_val, preds)),
            "log_loss": float(log_loss(y_val, preds_proba, labels=[0, 1, 2])),
            "best_iteration": int(best_it) if best_it is not None else 300,
            "n_estimators": int(n_trees),
        })

    best_n_estimators = max(10, int(round(np.mean(best_iterations))))

    # Reentrena el modelo final con TODO el tramo train usando el n_estimators promedio
    final_model = XGBClassifier(
        n_estimators=best_n_estimators,
        max_depth=4,
        learning_rate=0.03,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.5,
        reg_lambda=1.5,
        objective="multi:softprob",
        num_class=3,
        eval_metric="mlogloss",
        random_state=42,
    )
    final_model.fit(X, y, verbose=False)

    return final_model, encoder, {
        "cv_folds": fold_metrics,
        "best_n_estimators": best_n_estimators,
    }


def calibrate_probabilities(model: XGBClassifier, X_val: np.ndarray, y_val: np.ndarray) -> CalibratedClassifierCV:
    """Calibración isotónica sobre el tramo exclusivo de calibración.
    `FrozenEstimator` es el reemplazo oficial de cv="prefit" desde sklearn 1.6.
    """
    calibrated = CalibratedClassifierCV(FrozenEstimator(model), method="isotonic")
    calibrated.fit(X_val, y_val)
    return calibrated


def split_dataset_three_ways(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Divide cronológicamente en TRES tramos:
    - train: 70%
    - calibración: 15%
    - test / backtest: 15%
    Devuelve (train_df, cal_df, test_df, split_dates).
    """
    n = len(df)
    train_end = int(n * TRAIN_SPLIT)
    cal_end = int(n * (TRAIN_SPLIT + CALIBRATION_SPLIT))

    train_df = df.iloc[:train_end].copy().reset_index(drop=True)
    cal_df = df.iloc[train_end:cal_end].copy().reset_index(drop=True)
    test_df = df.iloc[cal_end:].copy().reset_index(drop=True)

    split_dates = {
        "train_start": str(train_df[DATE_COLUMN].min()),
        "train_end": str(train_df[DATE_COLUMN].max()),
        "cal_start": str(cal_df[DATE_COLUMN].min()),
        "cal_end": str(cal_df[DATE_COLUMN].max()),
        "test_start": str(test_df[DATE_COLUMN].min()),
        "test_end": str(test_df[DATE_COLUMN].max()),
    }
    return train_df, cal_df, test_df, split_dates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", required=True, help="Ruta al parquet de features")
    parser.add_argument("--output-dir", default="models")
    parser.add_argument("--model-version", default="v1")
    args = parser.parse_args()

    df = load_dataset(args.features)

    # 1. División cronológica en tres tramos sin fuga: train (70%), calibración (15%), test (15%)
    train_df, cal_df, test_df, split_dates = split_dataset_three_ways(df)

    # 2. CV temporal sobre train_df solo para elegir n_estimators, reentrenando con TODO train_df
    model, encoder, metrics = time_series_cv_train(train_df)

    # 3. Calibración isotónica ÚNICAMENTE con el tramo de calibración
    X_cal = cal_df[FEATURE_COLUMNS].values
    y_cal = encoder.transform(cal_df[TARGET_COLUMN].values)
    calibrated_model = calibrate_probabilities(model, X_cal, y_cal)

    metrics["split_dates"] = split_dates
    metrics["split_sizes"] = {
        "train": len(train_df),
        "calibration": len(cal_df),
        "test": len(test_df),
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(calibrated_model, output_dir / f"classifier_{args.model_version}.joblib")
    joblib.dump(encoder, output_dir / f"label_encoder_{args.model_version}.joblib")

    with open(output_dir / f"metrics_{args.model_version}.json", "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"Modelo guardado en {output_dir}.")
    print(f"Mejor n_estimators (media CV): {metrics['best_n_estimators']}")
    print(f"Cortes de fechas: {split_dates}")
    print(f"Tamaños: {metrics['split_sizes']}")


if __name__ == "__main__":
    main()
