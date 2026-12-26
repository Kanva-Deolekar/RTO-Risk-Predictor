"""CLI runner to extract eligible orders from MongoDB Atlas and run preprocessing.

Usage (from project root):
    python scripts/run_preprocessing.py
    python scripts/run_preprocessing.py --seller-id <seller_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.pipelines.preprocessing import (
    fetch_orders_from_mongodb,
    run_preprocessing_pipeline,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run leak-free preprocessing on historical MongoDB orders."
    )
    parser.add_argument("--seller-id", default=None, help="Optional seller_id filter.")
    parser.add_argument("--train-ratio", type=float, default=0.8, help="Chronological train split ratio.")
    args = parser.parse_args()

    raw_records = fetch_orders_from_mongodb(seller_id=args.seller_id)
    print(f"Fetched {len(raw_records)} raw order record(s) from MongoDB Atlas.")

    result = run_preprocessing_pipeline(
        raw_records,
        train_ratio=args.train_ratio,
        save_dir=ROOT_DIR / "datasets" / "processed",
        preprocessor_path=ROOT_DIR / "ml" / "artifacts" / "preprocessor.joblib",
    )

    print("\n=== DATA QUALITY REPORT ===")
    print(json.dumps(result["report"], indent=2))

    if result["report"]["eligible_records"] == 0:
        print(
            "\nNote: No eligible historical orders (Delivered/RTO) were found in MongoDB yet. "
            "Upload historical orders via /orders -> Upload CSV, then re-run this script."
        )
    else:
        print("\nSaved processed artifacts to datasets/processed/ and ml/artifacts/preprocessor.joblib")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
