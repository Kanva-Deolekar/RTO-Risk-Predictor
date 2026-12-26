"""CLI script to train, evaluate, compare, and save RTO prediction models.

Usage (from project root):
    python scripts/train_models.py
    python scripts/train_models.py --save-metrics-db
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.pipelines.preprocessing import fetch_orders_from_mongodb
from ml.training.train import train_from_raw_records


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and compare RTO prediction models.")
    parser.add_argument("--seller-id", default=None, help="Optional seller_id filter.")
    parser.add_argument("--train-ratio", type=float, default=0.8, help="Chronological train split ratio.")
    parser.add_argument(
        "--save-metrics-db",
        action="store_true",
        help="Also persist evaluation metrics into MongoDB model_metrics collection.",
    )
    args = parser.parse_args()

    raw_records = fetch_orders_from_mongodb(seller_id=args.seller_id)
    print(f"Fetched {len(raw_records)} raw order record(s) from MongoDB Atlas.")

    result = train_from_raw_records(
        raw_records,
        artifacts_dir=ROOT_DIR / "ml" / "artifacts",
        processed_dir=ROOT_DIR / "datasets" / "processed",
        train_ratio=args.train_ratio,
    )

    if not result["trained"]:
        print(f"\n[SKIPPED] {result['reason']}")
        print("Upload historical Delivered/RTO orders via /orders -> Upload CSV, then re-run this script.")
        return 0

    meta = result["metadata"]
    print("\n=== MODEL TRAINING COMPLETE ===")
    print(f"Selected Model : {meta['selected_model']}")
    print(f"Model Version  : {meta['model_version']}")
    print(f"Calibrated     : {meta['calibrated']}")
    print(f"Prod Ready     : {meta['production_ready']}")
    print("\nEvaluation Metrics:")
    print(json.dumps(meta["evaluation_metrics"], indent=2))
    if meta["limitations"]:
        print("\nLimitations:")
        for lim in meta["limitations"]:
            print(f"- {lim}")

    if args.save_metrics_db:
        from backend import create_app
        from backend.database import ModelMetricsRepository, close_db, get_db

        app = create_app()
        with app.app_context():
            repo = ModelMetricsRepository(get_db(app))
            repo.record_metrics(
                model_version=meta["model_version"],
                training_date=meta["training_date"],
                evaluation_metrics=meta["evaluation_metrics"],
                dataset_info=meta["dataset_info"],
            )
            close_db(app)
        print("\n[OK] Saved evaluation metrics to MongoDB Atlas 'model_metrics' collection.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
