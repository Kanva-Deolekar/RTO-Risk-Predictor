"""RTO prediction model training, hyperparameter tuning, evaluation, and selection.

Trains and compares:
1. Logistic Regression (class-weighted)
2. Random Forest Classifier (balanced_subsample)
3. XGBoost Classifier (scale_pos_weight tuned to train imbalance)

Selection prioritizes PR-AUC (Average Precision) with F1-score and Recall as
tie-breakers to properly reward identifying actual RTO orders (class 1).
Never selects solely on accuracy and explicitly flags small-dataset limitations.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit
from xgboost import XGBClassifier

from ml.pipelines.preprocessing import (
    ALL_MODEL_INPUT_FEATURES,
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERICAL_FEATURES,
    build_preprocessor,
    chronological_split,
    run_preprocessing_pipeline,
)

MIN_PRODUCTION_TOTAL_ROWS = 200
MIN_PRODUCTION_VAL_ROWS = 40
MIN_CLASS_SAMPLES_FOR_TUNE = 6


def compute_class_imbalance(y: np.ndarray) -> dict[str, Any]:
    """Compute class counts, RTO ratio, and positive class weight."""
    total = int(len(y))
    pos = int(np.sum(y == 1))
    neg = int(np.sum(y == 0))
    ratio = (neg / pos) if pos > 0 else 1.0
    return {
        "total_samples": total,
        "delivered_count": neg,
        "rto_count": pos,
        "rto_rate": round(pos / total, 4) if total > 0 else 0.0,
        "neg_to_pos_ratio": round(ratio, 4),
    }


def _evaluate_model(model: Any, X_val: np.ndarray, y_val: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    """Compute comprehensive binary classification metrics focused on RTO recall."""
    probs = model.predict_proba(X_val)[:, 1]
    preds = (probs >= threshold).astype(int)

    precision = float(precision_score(y_val, preds, zero_division=0))
    recall = float(recall_score(y_val, preds, zero_division=0))
    f1 = float(f1_score(y_val, preds, zero_division=0))

    both_classes = len(np.unique(y_val)) == 2
    roc_auc = float(roc_auc_score(y_val, probs)) if both_classes else None
    pr_auc = float(average_precision_score(y_val, probs)) if both_classes else None

    cm = confusion_matrix(y_val, preds, labels=[0, 1]).tolist()
    p_curve, r_curve, t_curve = precision_recall_curve(y_val, probs) if both_classes else ([], [], [])

    return {
        "threshold": threshold,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
        "pr_auc": round(pr_auc, 4) if pr_auc is not None else None,
        "confusion_matrix": {
            "labels": ["delivered_0", "rto_1"],
            "matrix": cm,
        },
        "precision_recall_curve": {
            "precision": [round(float(x), 4) for x in p_curve],
            "recall": [round(float(x), 4) for x in r_curve],
            "thresholds": [round(float(x), 4) for x in t_curve],
        },
    }


def _selection_score(metrics: dict[str, Any]) -> tuple[float, float, float]:
    """Ranking tuple prioritizing PR-AUC -> F1-score -> Recall (never accuracy alone)."""
    pr = metrics["pr_auc"] if metrics["pr_auc"] is not None else -1.0
    return (pr, metrics["f1_score"], metrics["recall"])


def _build_candidate_configs(scale_pos_weight: float, random_state: int) -> dict[str, tuple[Any, dict[str, list[Any]]]]:
    """Define the three candidate models and compact hyperparameter search spaces."""
    return {
        "logistic_regression": (
            LogisticRegression(
                class_weight="balanced",
                max_iter=1000,
                random_state=random_state,
            ),
            {"C": [0.05, 0.1, 0.5, 1.0, 2.0, 5.0]},
        ),
        "random_forest": (
            RandomForestClassifier(
                class_weight="balanced_subsample",
                random_state=random_state,
                n_jobs=-1,
            ),
            {
                "n_estimators": [100, 200],
                "max_depth": [4, 8, 12, None],
                "min_samples_leaf": [1, 2, 4],
            },
        ),
        "xgboost": (
            XGBClassifier(
                scale_pos_weight=scale_pos_weight,
                eval_metric="logloss",
                random_state=random_state,
                n_jobs=-1,
            ),
            {
                "n_estimators": [100, 200],
                "max_depth": [3, 5, 7],
                "learning_rate": [0.03, 0.05, 0.1],
                "subsample": [0.8, 1.0],
                "colsample_bytree": [0.8, 1.0],
            },
        ),
    }


def _fit_and_tune(
    estimator: Any,
    param_grid: dict[str, list[Any]],
    X_train: np.ndarray,
    y_train: np.ndarray,
    *,
    random_state: int,
) -> tuple[Any, dict[str, Any]]:
    """Tune hyperparameters with TimeSeriesSplit when enough samples exist."""
    min_class = min(int(np.sum(y_train == 0)), int(np.sum(y_train == 1)))
    can_tune = len(y_train) >= 24 and min_class >= MIN_CLASS_SAMPLES_FOR_TUNE

    if not can_tune:
        estimator.fit(X_train, y_train)
        return estimator, {"tuned": False, "best_params": {}}

    n_splits = min(3, max(2, len(y_train) // 20))
    tscv = TimeSeriesSplit(n_splits=n_splits)
    search = RandomizedSearchCV(
        estimator=estimator,
        param_distributions=param_grid,
        n_iter=min(6, sum(len(v) for v in param_grid.values())),
        scoring="average_precision",
        cv=tscv,
        random_state=random_state,
        n_jobs=1,
        error_score="raise",
    )
    try:
        search.fit(X_train, y_train)
        return search.best_estimator_, {"tuned": True, "best_params": search.best_params_}
    except ValueError:
        # Fallback if a time-series fold contains only a single class
        estimator.fit(X_train, y_train)
        return estimator, {"tuned": False, "best_params": {}}


def _maybe_calibrate(model: Any, X_train: np.ndarray, y_train: np.ndarray) -> tuple[Any, bool]:
    """Apply sigmoid probability calibration when dataset size safely supports it."""
    min_class = min(int(np.sum(y_train == 0)), int(np.sum(y_train == 1)))
    if len(y_train) >= 60 and min_class >= 15:
        calibrator = CalibratedClassifierCV(estimator=model, method="sigmoid", cv=3)
        calibrator.fit(X_train, y_train)
        return calibrator, True
    return model, False


def _assess_readiness(
    total_eligible: int,
    val_records: int,
    y_train: np.ndarray,
    y_val: np.ndarray,
) -> tuple[bool, list[str]]:
    """Evaluate honestly whether the dataset supports production claims."""
    limitations: list[str] = []
    if total_eligible < MIN_PRODUCTION_TOTAL_ROWS:
        limitations.append(
            f"Dataset has only {total_eligible} eligible historical orders "
            f"(minimum recommended for production readiness: {MIN_PRODUCTION_TOTAL_ROWS})."
        )
    if val_records < MIN_PRODUCTION_VAL_ROWS:
        limitations.append(
            f"Validation split has only {val_records} orders "
            f"(minimum recommended for reliable evaluation: {MIN_PRODUCTION_VAL_ROWS})."
        )
    if len(np.unique(y_train)) < 2 or len(np.unique(y_val)) < 2:
        limitations.append(
            "One or both splits lack both classes (Delivered=0 and RTO=1); "
            "ROC-AUC and PR-AUC cannot be reliably estimated."
        )
    return len(limitations) == 0, limitations


def _render_markdown_report(metadata: dict[str, Any]) -> str:
    """Create a clear, honest human-readable evaluation report in Markdown."""
    lines = [
        f"# RTO Prediction Model Evaluation Report (`{metadata['model_version']}`)",
        "",
        f"- **Training Date (UTC):** {metadata['training_date']}",
        f"- **Selected Model:** `{metadata['selected_model']}`",
        f"- **Calibrated Probabilities:** `{metadata['calibrated']}`",
        f"- **Production Ready:** `{metadata['production_ready']}`",
        "",
        "## Class Imbalance Summary",
        "",
        f"- Training samples: **{metadata['train_class_imbalance']['total_samples']}** "
        f"(Delivered: {metadata['train_class_imbalance']['delivered_count']}, "
        f"RTO: {metadata['train_class_imbalance']['rto_count']}, "
        f"RTO Rate: {metadata['train_class_imbalance']['rto_rate'] * 100:.2f}%)",
        f"- Validation samples: **{metadata['val_class_imbalance']['total_samples']}** "
        f"(Delivered: {metadata['val_class_imbalance']['delivered_count']}, "
        f"RTO: {metadata['val_class_imbalance']['rto_count']}, "
        f"RTO Rate: {metadata['val_class_imbalance']['rto_rate'] * 100:.2f}%)",
        "",
        "## Model Comparison (Validation Set)",
        "",
        "| Model | PR-AUC | ROC-AUC | F1-Score | Recall (RTO) | Precision (RTO) | Tuned |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, info in metadata["model_comparison"].items():
        m = info["metrics"]
        lines.append(
            f"| `{name}` | {m['pr_auc']} | {m['roc_auc']} | {m['f1_score']} | "
            f"{m['recall']} | {m['precision']} | {info['tuned']} |"
        )

    lines.extend(
        [
            "",
            "## Selection Rationale",
            "",
            metadata["selection_rationale"],
            "",
            "## Limitations",
            "",
        ]
    )
    if metadata["limitations"]:
        for item in metadata["limitations"]:
            lines.append(f"- {item}")
    else:
        lines.append("- No critical sample-size limitations detected on the current evaluation split.")
    lines.append("")
    return "\n".join(lines)


def train_and_select_models(
    *,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    preprocessor: Any,
    feature_names: list[str],
    artifacts_dir: str | Path = "ml/artifacts",
    dataset_info: dict[str, Any] | None = None,
    model_version: str | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train Logistic Regression, Random Forest, and XGBoost; evaluate & save best model."""
    if X_train is None or y_train is None or len(y_train) == 0:
        raise ValueError("Cannot train models on an empty training dataset.")
    if len(np.unique(y_train)) < 2:
        raise ValueError(
            "Training data must contain both classes (0=Delivered and 1=RTO) to train classifiers."
        )
    if X_val is None or y_val is None or len(y_val) == 0:
        raise ValueError("Validation dataset is empty; need more historical orders to evaluate.")

    train_imbalance = compute_class_imbalance(y_train)
    val_imbalance = compute_class_imbalance(y_val)
    scale_pos_weight = max(1.0, train_imbalance["neg_to_pos_ratio"])

    candidates = _build_candidate_configs(scale_pos_weight, random_state)
    comparison: dict[str, dict[str, Any]] = {}
    fitted_models: dict[str, Any] = {}

    for name, (estimator, param_grid) in candidates.items():
        best_est, tune_info = _fit_and_tune(
            estimator,
            param_grid,
            X_train,
            y_train,
            random_state=random_state,
        )
        metrics = _evaluate_model(best_est, X_val, y_val)
        fitted_models[name] = best_est
        comparison[name] = {
            "tuned": tune_info["tuned"],
            "best_params": tune_info["best_params"],
            "metrics": metrics,
        }

    # Select best model primarily by PR-AUC -> F1 -> Recall
    selected_name = max(
        comparison.keys(),
        key=lambda k: _selection_score(comparison[k]["metrics"]),
    )
    selected_model = fitted_models[selected_name]
    selected_model, is_calibrated = _maybe_calibrate(selected_model, X_train, y_train)
    final_metrics = _evaluate_model(selected_model, X_val, y_val)

    total_eligible = int(len(y_train) + len(y_val))
    production_ready, limitations = _assess_readiness(
        total_eligible, len(y_val), y_train, y_val
    )

    version = model_version or f"rto-v{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    training_date = datetime.now(timezone.utc).isoformat()

    rationale = (
        f"Selected '{selected_name}' based on validation PR-AUC "
        f"({final_metrics['pr_auc']}), F1-score ({final_metrics['f1_score']}), "
        f"and RTO recall ({final_metrics['recall']}). Accuracy alone was not used "
        f"because RTO detection is an imbalanced classification problem."
    )

    metadata: dict[str, Any] = {
        "model_version": version,
        "training_date": training_date,
        "selected_model": selected_name,
        "calibrated": is_calibrated,
        "production_ready": production_ready,
        "limitations": limitations,
        "selection_rationale": rationale,
        "evaluation_metrics": final_metrics,
        "model_comparison": comparison,
        "train_class_imbalance": train_imbalance,
        "val_class_imbalance": val_imbalance,
        "feature_configuration": {
            "numerical_features": NUMERICAL_FEATURES,
            "categorical_features": CATEGORICAL_FEATURES,
            "binary_features": BINARY_FEATURES,
            "raw_input_features": ALL_MODEL_INPUT_FEATURES,
            "transformed_feature_count": len(feature_names),
            "transformed_feature_names": feature_names,
        },
        "dataset_info": dataset_info or {"total_eligible": total_eligible},
    }

    out_dir = Path(artifacts_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(selected_model, out_dir / "rto_model.joblib")
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")
    (out_dir / "model_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (out_dir / "evaluation_report.md").write_text(
        _render_markdown_report(metadata), encoding="utf-8"
    )

    return metadata


def train_from_raw_records(
    raw_records: list[dict[str, Any]],
    *,
    artifacts_dir: str | Path = "ml/artifacts",
    processed_dir: str | Path = "datasets/processed",
    train_ratio: float = 0.8,
    model_version: str | None = None,
) -> dict[str, Any]:
    """End-to-end training helper chaining preprocessing -> model selection -> artifacts."""
    prep_result = run_preprocessing_pipeline(
        raw_records,
        train_ratio=train_ratio,
        save_dir=processed_dir,
        preprocessor_path=Path(artifacts_dir) / "preprocessor.joblib",
    )
    report = prep_result["report"]
    if report["eligible_records"] == 0:
        return {
            "trained": False,
            "reason": "No eligible historical orders (Delivered/RTO) available for training.",
            "data_quality_report": report,
        }

    metadata = train_and_select_models(
        X_train=prep_result["X_train"],
        y_train=prep_result["y_train"],
        X_val=prep_result["X_val"],
        y_val=prep_result["y_val"],
        preprocessor=prep_result["preprocessor"],
        feature_names=prep_result["feature_names"],
        artifacts_dir=artifacts_dir,
        dataset_info={
            "total_records": report["total_records"],
            "eligible_records": report["eligible_records"],
            "delivered_records": report["delivered_records"],
            "rto_records": report["rto_records"],
            "split": report["split"],
        },
        model_version=model_version,
    )
    return {
        "trained": True,
        "metadata": metadata,
        "data_quality_report": report,
    }
