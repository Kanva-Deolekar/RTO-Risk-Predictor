"""Unit tests for training, model comparison, evaluation report, and inference."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import numpy as np

from ml.inference.predictor import RTOPredictor, classify_risk
from ml.training.train import train_from_raw_records


def _build_synthetic_orders(n: int = 80) -> list[dict]:
    """Generate deterministic in-memory test orders (never saved to MongoDB)."""
    rng = np.random.default_rng(42)
    base_time = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)
    records: list[dict] = []

    for i in range(n):
        payment = "COD" if rng.random() < 0.6 else "Prepaid"
        category = str(rng.choice(["Apparel", "Footwear", "Electronics", "Beauty"]))
        pincode = str(rng.choice(["400053", "560038", "226001", "800001"]))
        amount = float(rng.integers(500, 4500))
        prev_orders = int(rng.integers(0, 6))
        prev_rtos = int(rng.integers(0, min(prev_orders, 3) + 1))

        # Construct realistic signal so all 3 models learn meaningful patterns
        logit = -1.2 + (1.4 if payment == "COD" else -0.8) + (0.9 if pincode in {"226001", "800001"} else -0.3)
        logit += 0.6 * (prev_rtos / max(1, prev_orders))
        prob = 1.0 / (1.0 + np.exp(-logit))
        outcome = "rto" if rng.random() < prob else "delivered"

        records.append(
            {
                "order_id": f"SYN-{i:04d}",
                "seller_id": "S-TEST",
                "customer_id": f"C-{i % 25:03d}",
                "order_value": amount,
                "payment_mode": payment,
                "product_category": category,
                "delivery_pincode": pincode,
                "order_timestamp": (base_time + timedelta(hours=i * 6)).isoformat(),
                "previous_order_count": prev_orders,
                "previous_rto_count": prev_rtos,
                "actual_outcome": outcome,
            }
        )
    return records


def test_train_compare_save_and_predict(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    processed_dir = tmp_path / "processed"
    records = _build_synthetic_orders(80)

    result = train_from_raw_records(
        records,
        artifacts_dir=artifacts_dir,
        processed_dir=processed_dir,
        train_ratio=0.8,
        model_version="test-v1",
    )
    assert result["trained"] is True
    meta = result["metadata"]

    # All 3 required models must be trained & compared
    assert set(meta["model_comparison"].keys()) == {
        "logistic_regression",
        "random_forest",
        "xgboost",
    }
    assert meta["selected_model"] in meta["model_comparison"]
    assert meta["model_version"] == "test-v1"

    # Required evaluation metrics present
    em = meta["evaluation_metrics"]
    for key in ("precision", "recall", "f1_score", "roc_auc", "pr_auc", "confusion_matrix", "precision_recall_curve"):
        assert key in em

    # Honest small-dataset limitation reporting
    assert meta["production_ready"] is False
    assert len(meta["limitations"]) > 0

    # Artifacts written
    assert (artifacts_dir / "rto_model.joblib").exists()
    assert (artifacts_dir / "preprocessor.joblib").exists()
    assert (artifacts_dir / "model_metadata.json").exists()
    assert (artifacts_dir / "evaluation_report.md").exists()

    loaded_meta = json.loads((artifacts_dir / "model_metadata.json").read_text(encoding="utf-8"))
    assert loaded_meta["selected_model"] == meta["selected_model"]

    # Inference wrapper loads saved artifacts cleanly & predicts probability in [0, 1]
    predictor = RTOPredictor(artifacts_dir)
    pred = predictor.predict(
        {
            "order_amount": 2999.0,
            "order_hour": 14,
            "order_day": 2,
            "customer_prev_orders": 3,
            "customer_prev_rtos": 2,
            "customer_hist_rto_rate": 0.67,
            "pincode_hist_rto_rate": 0.42,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "pincode_prefix": "226",
            "is_repeat_customer": 1,
        }
    )
    assert 0.0 <= pred["rto_probability"] <= 1.0
    assert pred["risk_category"] in {"low", "medium", "high"}
    assert pred["model_version"] == "test-v1"
    assert pred["production_ready"] is False


def test_empty_records_skips_training_gracefully(tmp_path):
    result = train_from_raw_records([], artifacts_dir=tmp_path / "artifacts", processed_dir=tmp_path / "processed")
    assert result["trained"] is False


def test_risk_category_thresholds():
    assert classify_risk(0.15) == "low"
    assert classify_risk(0.50) == "medium"
    assert classify_risk(0.80) == "high"
