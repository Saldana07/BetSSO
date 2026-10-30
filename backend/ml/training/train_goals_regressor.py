"""Entrenamiento de regresores LightGBM para goles esperados (home/away),
usados como complemento/blend del modelo de Poisson puro en poisson_xg.py.

Se entrenan dos regresores independientes (home_goals, away_goals) sobre
las mismas features, con el mismo esquema de 3 tramos (train 70%, calibración 15%, test 15%),
early stopping real con callback durante el CV temporal para seleccionar n_estimators,
y reentrenamiento final con TODO el tramo train.
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor, early_stopping
from sklearn.metrics import mean_poisson_deviance
from sklearn.model_selection import TimeSeriesSplit

from ml.training.train_classifier import FEATURE_COLUMNS, load_dataset, split_dataset_three_ways


def train_goals_model(
    train_df: pd.DataFrame, target_col: str, n_splits: int = 5
) -> tuple[LGBMRegressor, dict]:
    """CV temporal sobre train_df para encontrar el n_estimators óptimo
    (media de best_iteration_ de los folds con early stopping real),
    y reentrenamiento del modelo final sobre TODO el tramo train.
    """
    X = train_df[FEATURE_COLUMNS].values
    y = train_df[target_col].values

    tscv = TimeSeriesSplit(n_splits=n_splits)
    deviances = []
    best_iterations = []

    for train_idx, val_idx in tscv.split(X):
        X_train, X_val = X[train_idx], X[val_idx]
        y_train, y_val = y[train_idx], y[val_idx]

        fold_model = LGBMRegressor(
            objective="poisson",         # asume conteo de goles ~ Poisson
            n_estimators=400,
            max_depth=5,
            num_leaves=16,               # bajo, para limitar complejidad/overfitting
            learning_rate=0.02,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=0.3,
            reg_lambda=1.0,
            min_child_samples=30,
            verbose=-1,
            random_state=42,
        )
        callbacks = [early_stopping(stopping_rounds=30, verbose=False)]
        fold_model.fit(X_train, y_train, eval_set=[(X_val, y_val)], callbacks=callbacks)

        best_it = getattr(fold_model, "best_iteration_", None)
        if best_it is not None and best_it > 0:
            best_iterations.append(best_it)
        else:
            best_iterations.append(400)

        preds = np.clip(fold_model.predict(X_val), 1e-3, None)
        deviances.append(float(mean_poisson_deviance(y_val, preds)))

    best_n_estimators = max(10, int(round(np.mean(best_iterations))))

    final_model = LGBMRegressor(
        objective="poisson",
        n_estimators=best_n_estimators,
        max_depth=5,
        num_leaves=16,
        learning_rate=0.02,
        subsample=0.8,
        colsample_bytree=0.8,
        reg_alpha=0.3,
        reg_lambda=1.0,
        min_child_samples=30,
        verbose=-1,
        random_state=42,
    )
    final_model.fit(X, y)

    metrics = {
        "fold_deviances": deviances,
        "best_iterations": best_iterations,
        "best_n_estimators": best_n_estimators,
    }
    return final_model, metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--features", required=True)
    parser.add_argument("--output-dir", default="models")
    parser.add_argument("--model-version", default="v1")
    args = parser.parse_args()

    df = load_dataset(args.features)

    # Mismos cortes cronológicos de 3 tramos que el clasificador
    train_df, cal_df, test_df, split_dates = split_dataset_three_ways(df)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    goals_metrics = {
        "split_dates": split_dates,
        "split_sizes": {
            "train": len(train_df),
            "calibration": len(cal_df),
            "test": len(test_df),
        },
    }

    for target, label in [("home_goals", "home"), ("away_goals", "away")]:
        model, metrics = train_goals_model(train_df, target)
        joblib.dump(model, output_dir / f"goals_{label}_{args.model_version}.joblib")
        goals_metrics[label] = metrics
        print(f"[{label}] n_estimators (media CV): {metrics['best_n_estimators']}, Poisson deviances: {metrics['fold_deviances']}")

    with open(output_dir / f"goals_metrics_{args.model_version}.json", "w") as f:
        json.dump(goals_metrics, f, indent=2)


if __name__ == "__main__":
    main()
