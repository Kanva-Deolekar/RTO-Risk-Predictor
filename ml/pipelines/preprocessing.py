"""Reproducible, leak-free historical order preprocessing pipeline.

Uses Pandas, NumPy, and Scikit-learn to:
1. Audit & clean historical orders (excluding Pending / unknown outcomes).
2. Remove duplicates and flag invalid order amounts & Indian pincodes.
3. Engineer point-in-time customer & pincode features using ONLY past orders.
4. Split chronologically to prevent temporal data leakage.
5. Fit a reusable ColumnTransformer (StandardScaler + OneHotEncoder) on train only.
6. Generate a structured data quality report.

NOTE: This module prepares features and transformers only. It does NOT train
the final ML classifier.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

PINCODE_RE = re.compile(r"^[1-9][0-9]{5}$")
ELIGIBLE_OUTCOMES = {"delivered": 0, "rto": 1}

NUMERICAL_FEATURES: list[str] = [
    "order_amount",
    "order_hour",
    "order_day",
    "customer_prev_orders",
    "customer_prev_rtos",
    "customer_hist_rto_rate",
    "pincode_hist_rto_rate",
]

CATEGORICAL_FEATURES: list[str] = [
    "payment_mode",
    "product_category",
    "pincode_prefix",
]

BINARY_FEATURES: list[str] = [
    "is_repeat_customer",
]

ALL_MODEL_INPUT_FEATURES: list[str] = (
    NUMERICAL_FEATURES + CATEGORICAL_FEATURES + BINARY_FEATURES
)

TARGET_COLUMN = "target_rto"


def fetch_orders_from_mongodb(seller_id: str | None = None) -> list[dict[str, Any]]:
    """Retrieve raw order records from MongoDB Atlas without modifying data."""
    from backend import create_app
    from backend.database import close_db, get_db

    app = create_app()
    with app.app_context():
        db = get_db(app)
        query: dict[str, Any] = {}
        if seller_id:
            query["seller_id"] = seller_id
        records = list(db.orders.find(query, {"_id": 0}))
        close_db(app)
    return records


def _is_valid_pincode(val: Any) -> bool:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return False
    text = str(val).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return bool(PINCODE_RE.match(text))


def audit_and_clean_orders(raw_records: list[dict[str, Any]]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Audit raw orders, drop non-eligible/duplicate/invalid rows, and return quality stats."""
    total_raw = len(raw_records)
    if total_raw == 0:
        empty_report = {
            "total_records": 0,
            "eligible_records": 0,
            "excluded_pending_or_unknown": 0,
            "delivered_records": 0,
            "rto_records": 0,
            "missing_values": {},
            "duplicate_records": 0,
            "invalid_order_amounts": 0,
            "invalid_pincodes": 0,
            "class_distribution": {"delivered": 0, "rto": 0, "delivered_pct": 0.0, "rto_pct": 0.0},
        }
        return pd.DataFrame(), empty_report

    df = pd.DataFrame(raw_records).copy()

    # Standardize expected columns so missing optional fields are audited cleanly
    expected_cols = [
        "order_id",
        "seller_id",
        "customer_id",
        "order_value",
        "payment_mode",
        "product_category",
        "delivery_pincode",
        "order_timestamp",
        "previous_order_count",
        "previous_rto_count",
        "actual_outcome",
    ]
    for col in expected_cols:
        if col not in df.columns:
            df[col] = np.nan

    # Count missing values on raw input
    missing_values = {
        col: int(df[col].isna().sum() + (df[col].astype(str).str.strip() == "").sum())
        for col in expected_cols
        if col in df.columns
    }
    # Avoid double-counting real NaN coerced to "nan"
    for col in expected_cols:
        raw_series = df[col]
        missing_values[col] = int(
            raw_series.isna().sum()
            + raw_series.dropna().map(lambda v: isinstance(v, str) and v.strip() == "").sum()
        )

    # Deduplicate on (seller_id, order_id) keeping earliest observation
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["seller_id", "order_id"], keep="first").copy()
    duplicate_records = int(before_dedup - len(df))

    # Normalize outcome & exclude Pending / unknown outcomes
    df["actual_outcome"] = df["actual_outcome"].astype(str).str.strip().str.lower()
    eligible_mask = df["actual_outcome"].isin(ELIGIBLE_OUTCOMES.keys())
    excluded_count = int((~eligible_mask).sum())
    df = df.loc[eligible_mask].copy()

    # Validate order_value (positive numeric)
    df["order_amount"] = pd.to_numeric(df["order_value"], errors="coerce")
    invalid_amount_mask = df["order_amount"].isna() | (df["order_amount"] <= 0)
    invalid_amounts = int(invalid_amount_mask.sum())
    df = df.loc[~invalid_amount_mask].copy()

    # Validate 6-digit Indian pincode
    valid_pin_mask = df["delivery_pincode"].map(_is_valid_pincode)
    invalid_pincodes = int((~valid_pin_mask).sum())
    df = df.loc[valid_pin_mask].copy()
    df["pincode"] = (
        df["delivery_pincode"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )

    # Parse timestamps safely & drop rows without valid timestamp for chronological ordering
    df["order_timestamp"] = pd.to_datetime(df["order_timestamp"], utc=True, errors="coerce")
    df = df.dropna(subset=["order_timestamp"]).copy()

    # Normalize categorical strings
    df["payment_mode"] = (
        df["payment_mode"].fillna("Unknown").astype(str).str.strip().map(
            lambda v: "COD" if v.upper() == "COD" else v.capitalize()
        )
    )
    df["product_category"] = (
        df["product_category"].fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    )

    # Target label (strictly NOT used as an input feature)
    df[TARGET_COLUMN] = df["actual_outcome"].map(ELIGIBLE_OUTCOMES).astype(int)

    delivered_count = int((df[TARGET_COLUMN] == 0).sum())
    rto_count = int((df[TARGET_COLUMN] == 1).sum())
    eligible_total = len(df)

    report = {
        "total_records": int(total_raw),
        "eligible_records": int(eligible_total),
        "excluded_pending_or_unknown": excluded_count,
        "delivered_records": delivered_count,
        "rto_records": rto_count,
        "missing_values": missing_values,
        "duplicate_records": duplicate_records,
        "invalid_order_amounts": invalid_amounts,
        "invalid_pincodes": invalid_pincodes,
        "class_distribution": {
            "delivered": delivered_count,
            "rto": rto_count,
            "delivered_pct": round((delivered_count / eligible_total) * 100, 2) if eligible_total else 0.0,
            "rto_pct": round((rto_count / eligible_total) * 100, 2) if eligible_total else 0.0,
        },
    }
    return df.reset_index(drop=True), report


def build_point_in_time_features(
    df: pd.DataFrame,
    *,
    smoothing_m: float = 10.0,
    global_prior_rto: float = 0.2,
) -> pd.DataFrame:
    """Compute leak-free features using ONLY information available at order time.

    Orders are sorted chronologically. For each order:
    - Customer history counts only strictly prior orders for (seller_id, customer_id).
    - Pincode historical RTO rate uses an expanding Bayesian-smoothed rate computed
      exclusively from strictly prior orders for (seller_id, pincode).
    - Current order's actual_outcome is ONLY appended to running state AFTER computing
      that order's features.
    """
    if df.empty:
        return df.copy()

    work = df.sort_values(["order_timestamp", "order_id"]).reset_index(drop=True).copy()

    # Order-time calendar features
    work["order_hour"] = work["order_timestamp"].dt.hour.astype(int)
    work["order_day"] = work["order_timestamp"].dt.dayofweek.astype(int)  # 0=Mon, 6=Sun
    work["pincode_prefix"] = work["pincode"].str[:3]

    # Running point-in-time state dictionaries (keyed by seller to prevent cross-seller leakage)
    cust_seen_orders: dict[tuple[str, str], int] = {}
    cust_seen_rtos: dict[tuple[str, str], int] = {}
    pin_seen_orders: dict[tuple[str, str], int] = {}
    pin_seen_rtos: dict[tuple[str, str], int] = {}

    prev_orders_list: list[int] = []
    prev_rtos_list: list[int] = []
    cust_rto_rate_list: list[float] = []
    pin_rto_rate_list: list[float] = []
    repeat_customer_list: list[int] = []

    for row in work.itertuples(index=False):
        seller_key = str(getattr(row, "seller_id", "") or "global")
        cust_key = (seller_key, str(getattr(row, "customer_id", "") or ""))
        pin_key = (seller_key, str(getattr(row, "pincode", "")))

        # Baseline history provided on the order itself (if present & valid)
        raw_prev_orders = pd.to_numeric(getattr(row, "previous_order_count", 0), errors="coerce")
        raw_prev_rtos = pd.to_numeric(getattr(row, "previous_rto_count", 0), errors="coerce")
        seed_orders = int(raw_prev_orders) if pd.notna(raw_prev_orders) and raw_prev_orders >= 0 else 0
        seed_rtos = int(raw_prev_rtos) if pd.notna(raw_prev_rtos) and raw_prev_rtos >= 0 else 0

        hist_orders = cust_seen_orders.get(cust_key, 0)
        hist_rtos = cust_seen_rtos.get(cust_key, 0)

        # Combine prior observed count without double counting if dataset already logged it
        eff_prev_orders = max(hist_orders, seed_orders)
        eff_prev_rtos = min(eff_prev_orders, max(hist_rtos, seed_rtos))

        cust_rate = (eff_prev_rtos / eff_prev_orders) if eff_prev_orders > 0 else 0.0
        is_repeat = 1 if eff_prev_orders > 0 else 0

        p_orders = pin_seen_orders.get(pin_key, 0)
        p_rtos = pin_seen_rtos.get(pin_key, 0)
        # Prior-smoothed historical pincode RTO rate (strictly past orders only)
        pin_rate = (p_rtos + smoothing_m * global_prior_rto) / (p_orders + smoothing_m)

        prev_orders_list.append(eff_prev_orders)
        prev_rtos_list.append(eff_prev_rtos)
        cust_rto_rate_list.append(round(float(cust_rate), 4))
        pin_rto_rate_list.append(round(float(pin_rate), 4))
        repeat_customer_list.append(is_repeat)

        # Update running histories ONLY AFTER extracting features for the current order
        outcome_val = int(getattr(row, TARGET_COLUMN))
        cust_seen_orders[cust_key] = hist_orders + 1
        cust_seen_rtos[cust_key] = hist_rtos + outcome_val
        pin_seen_orders[pin_key] = p_orders + 1
        pin_seen_rtos[pin_key] = p_rtos + outcome_val

    work["customer_prev_orders"] = prev_orders_list
    work["customer_prev_rtos"] = prev_rtos_list
    work["customer_hist_rto_rate"] = cust_rto_rate_list
    work["pincode_hist_rto_rate"] = pin_rto_rate_list
    work["is_repeat_customer"] = repeat_customer_list

    return work


def chronological_split(
    df: pd.DataFrame,
    *,
    train_ratio: float = 0.8,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a time-sorted DataFrame chronologically into train and validation sets."""
    if df.empty:
        return df.copy(), df.copy()

    ordered = df.sort_values(["order_timestamp", "order_id"]).reset_index(drop=True)
    n = len(ordered)
    if n < 2:
        return ordered.copy(), ordered.iloc[0:0].copy()

    split_idx = max(1, min(n - 1, int(round(n * train_ratio))))
    return ordered.iloc[:split_idx].copy(), ordered.iloc[split_idx:].copy()


def build_preprocessor() -> ColumnTransformer:
    """Create a reproducible Scikit-learn ColumnTransformer for train & inference."""
    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="constant", fill_value="Unknown")),
            (
                "encoder",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            ),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, NUMERICAL_FEATURES),
            ("cat", categorical_pipeline, CATEGORICAL_FEATURES),
            ("bin", "passthrough", BINARY_FEATURES),
        ],
        remainder="drop",
    )


def summarize_features(df: pd.DataFrame) -> dict[str, Any]:
    """Produce summary statistics for engineered numerical & categorical features."""
    if df.empty:
        return {"numerical": {}, "categorical_unique_counts": {}}

    num_summary: dict[str, dict[str, float]] = {}
    for col in NUMERICAL_FEATURES + BINARY_FEATURES:
        if col in df.columns:
            series = pd.to_numeric(df[col], errors="coerce").dropna()
            num_summary[col] = {
                "mean": round(float(series.mean()), 4) if len(series) else 0.0,
                "std": round(float(series.std(ddof=0)), 4) if len(series) else 0.0,
                "min": round(float(series.min()), 4) if len(series) else 0.0,
                "max": round(float(series.max()), 4) if len(series) else 0.0,
            }

    cat_summary = {
        col: int(df[col].nunique(dropna=True))
        for col in CATEGORICAL_FEATURES
        if col in df.columns
    }
    return {"numerical": num_summary, "categorical_unique_counts": cat_summary}


def run_preprocessing_pipeline(
    raw_records: list[dict[str, Any]],
    *,
    train_ratio: float = 0.8,
    save_dir: str | Path | None = None,
    preprocessor_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the full preprocessing workflow without training any final ML model."""
    cleaned_df, report = audit_and_clean_orders(raw_records)

    if cleaned_df.empty:
        report["split"] = {"train_records": 0, "val_records": 0, "strategy": "chronological"}
        report["feature_summary"] = {"numerical": {}, "categorical_unique_counts": {}}
        report["transformed_feature_count"] = 0
        return {
            "report": report,
            "preprocessor": None,
            "X_train": None,
            "X_val": None,
            "y_train": None,
            "y_val": None,
            "feature_names": [],
        }

    featured_df = build_point_in_time_features(cleaned_df)
    train_df, val_df = chronological_split(featured_df, train_ratio=train_ratio)

    preprocessor = build_preprocessor()
    X_train = preprocessor.fit_transform(train_df[ALL_MODEL_INPUT_FEATURES])
    y_train = train_df[TARGET_COLUMN].to_numpy(dtype=int)

    if not val_df.empty:
        X_val = preprocessor.transform(val_df[ALL_MODEL_INPUT_FEATURES])
        y_val = val_df[TARGET_COLUMN].to_numpy(dtype=int)
    else:
        X_val = np.empty((0, X_train.shape[1]), dtype=float)
        y_val = np.empty((0,), dtype=int)

    feature_names = list(preprocessor.get_feature_names_out())

    report["split"] = {
        "strategy": "chronological",
        "train_ratio": train_ratio,
        "train_records": int(len(train_df)),
        "val_records": int(len(val_df)),
        "train_start": train_df["order_timestamp"].min().isoformat(),
        "train_end": train_df["order_timestamp"].max().isoformat(),
        "val_start": val_df["order_timestamp"].min().isoformat() if not val_df.empty else None,
        "val_end": val_df["order_timestamp"].max().isoformat() if not val_df.empty else None,
    }
    report["feature_summary"] = summarize_features(featured_df)
    report["transformed_feature_count"] = len(feature_names)
    report["input_features"] = list(ALL_MODEL_INPUT_FEATURES)

    if save_dir is not None:
        out_dir = Path(save_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        featured_df[ALL_MODEL_INPUT_FEATURES + [TARGET_COLUMN, "order_timestamp"]].to_csv(
            out_dir / "processed_orders_features.csv", index=False
        )
        np.save(out_dir / "X_train.npy", X_train)
        np.save(out_dir / "X_val.npy", X_val)
        np.save(out_dir / "y_train.npy", y_train)
        np.save(out_dir / "y_val.npy", y_val)
        (out_dir / "data_quality_report.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )

    if preprocessor_path is not None:
        prep_path = Path(preprocessor_path)
        prep_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(preprocessor, prep_path)

    return {
        "report": report,
        "preprocessor": preprocessor,
        "X_train": X_train,
        "X_val": X_val,
        "y_train": y_train,
        "y_val": y_val,
        "feature_names": feature_names,
    }
