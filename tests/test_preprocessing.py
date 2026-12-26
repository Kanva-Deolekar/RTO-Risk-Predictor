"""Unit tests for the leak-free historical order preprocessing pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.pipelines.preprocessing import (
    audit_and_clean_orders,
    build_point_in_time_features,
    chronological_split,
    run_preprocessing_pipeline,
)


def _sample_records() -> list[dict]:
    """Synthetic in-memory test records only (never persisted to MongoDB)."""
    return [
        {
            "order_id": "O1",
            "seller_id": "S1",
            "customer_id": "C1",
            "order_value": 1200,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "delivery_pincode": "400053",
            "order_timestamp": "2026-10-01T10:00:00Z",
            "previous_order_count": 0,
            "previous_rto_count": 0,
            "actual_outcome": "delivered",
        },
        {
            "order_id": "O2",
            "seller_id": "S1",
            "customer_id": "C1",
            "order_value": 2400,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "delivery_pincode": "400053",
            "order_timestamp": "2026-10-05T14:00:00Z",
            "previous_order_count": 0,
            "previous_rto_count": 0,
            "actual_outcome": "rto",
        },
        {
            "order_id": "O3",
            "seller_id": "S1",
            "customer_id": "C1",
            "order_value": 1800,
            "payment_mode": "Prepaid",
            "product_category": "Footwear",
            "delivery_pincode": "400053",
            "order_timestamp": "2026-10-10T18:00:00Z",
            "previous_order_count": 0,
            "previous_rto_count": 0,
            "actual_outcome": "delivered",
        },
        {
            "order_id": "O4",
            "seller_id": "S1",
            "customer_id": "C2",
            "order_value": 999,
            "payment_mode": "Prepaid",
            "product_category": "Beauty",
            "delivery_pincode": "560038",
            "order_timestamp": "2026-10-12T09:00:00Z",
            "previous_order_count": 0,
            "previous_rto_count": 0,
            "actual_outcome": "delivered",
        },
        {
            "order_id": "O5",
            "seller_id": "S1",
            "customer_id": "C3",
            "order_value": 3100,
            "payment_mode": "COD",
            "product_category": "Electronics",
            "delivery_pincode": "226001",
            "order_timestamp": "2026-10-20T16:00:00Z",
            "previous_order_count": 0,
            "previous_rto_count": 0,
            "actual_outcome": "rto",
        },
        # Duplicate of O1
        {
            "order_id": "O1",
            "seller_id": "S1",
            "customer_id": "C1",
            "order_value": 1200,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "delivery_pincode": "400053",
            "order_timestamp": "2026-10-01T10:00:00Z",
            "actual_outcome": "delivered",
        },
        # Pending (must be excluded)
        {
            "order_id": "O-PENDING",
            "seller_id": "S1",
            "customer_id": "C4",
            "order_value": 1500,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "delivery_pincode": "110001",
            "order_timestamp": "2026-10-25T10:00:00Z",
            "actual_outcome": "pending",
        },
        # Invalid amount
        {
            "order_id": "O-BAD-AMT",
            "seller_id": "S1",
            "customer_id": "C5",
            "order_value": -100,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "delivery_pincode": "110001",
            "order_timestamp": "2026-10-26T10:00:00Z",
            "actual_outcome": "rto",
        },
        # Invalid pincode
        {
            "order_id": "O-BAD-PIN",
            "seller_id": "S1",
            "customer_id": "C6",
            "order_value": 750,
            "payment_mode": "Prepaid",
            "product_category": "Beauty",
            "delivery_pincode": "00123",
            "order_timestamp": "2026-10-27T10:00:00Z",
            "actual_outcome": "delivered",
        },
    ]


def test_audit_and_clean_excludes_pending_duplicates_and_invalid():
    cleaned, report = audit_and_clean_orders(_sample_records())
    assert report["total_records"] == 9
    assert report["duplicate_records"] == 1
    assert report["excluded_pending_or_unknown"] == 1
    assert report["invalid_order_amounts"] == 1
    assert report["invalid_pincodes"] == 1
    assert report["eligible_records"] == 5
    assert report["delivered_records"] == 3
    assert report["rto_records"] == 2
    assert len(cleaned) == 5


def test_point_in_time_features_have_no_data_leakage():
    cleaned, _ = audit_and_clean_orders(_sample_records())
    featured = build_point_in_time_features(cleaned, smoothing_m=10.0, global_prior_rto=0.2)

    o1 = featured.loc[featured["order_id"] == "O1"].iloc[0]
    o2 = featured.loc[featured["order_id"] == "O2"].iloc[0]
    o3 = featured.loc[featured["order_id"] == "O3"].iloc[0]

    # O1 is C1's first order: must NOT see future O2 RTO
    assert o1["customer_prev_orders"] == 0
    assert o1["customer_prev_rtos"] == 0
    assert o1["customer_hist_rto_rate"] == 0.0
    assert o1["is_repeat_customer"] == 0
    assert o1["pincode_hist_rto_rate"] == 0.2  # Pure prior (0 past orders)

    # O2 sees O1 (delivered): still 0 RTOs!
    assert o2["customer_prev_orders"] == 1
    assert o2["customer_prev_rtos"] == 0
    assert o2["is_repeat_customer"] == 1
    assert o2["pincode_hist_rto_rate"] < 0.2  # Decreased after 1 delivered order

    # O3 sees O1 (delivered) + O2 (rto) -> 1/2 = 0.5 RTO rate
    assert o3["customer_prev_orders"] == 2
    assert o3["customer_prev_rtos"] == 1
    assert o3["customer_hist_rto_rate"] == 0.5


def test_chronological_split_and_reproducible_pipeline(tmp_path):
    result = run_preprocessing_pipeline(
        _sample_records(),
        train_ratio=0.8,
        save_dir=tmp_path / "processed",
        preprocessor_path=tmp_path / "preprocessor.joblib",
    )

    report = result["report"]
    assert report["split"]["strategy"] == "chronological"
    assert report["split"]["train_records"] == 4
    assert report["split"]["val_records"] == 1
    assert pd.Timestamp(report["split"]["train_end"]) <= pd.Timestamp(report["split"]["val_start"])

    assert result["X_train"].shape == (4, report["transformed_feature_count"])
    assert result["X_val"].shape == (1, report["transformed_feature_count"])
    assert not np.isnan(result["X_train"]).any()
    assert not np.isnan(result["X_val"]).any()

    # Check artifacts saved
    assert (tmp_path / "processed" / "data_quality_report.json").exists()
    assert (tmp_path / "preprocessor.joblib").exists()


def test_empty_dataset_handled_cleanly():
    result = run_preprocessing_pipeline([])
    assert result["report"]["total_records"] == 0
    assert result["report"]["eligible_records"] == 0
    assert result["preprocessor"] is None
