"""Safe MongoDB Atlas connection & collection verification script.

Usage (from project root):
    python scripts/test_db_connection.py
    python scripts/test_db_connection.py --roundtrip

Default mode is strictly read-only after ensuring collections/indexes exist.
Passing --roundtrip inserts ONE temporary test record in 'model_metrics',
retrieves it to verify read/write, and deletes ONLY that temporary record.
Never prints MONGODB_URI or any database credentials.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import create_app
from backend.database import ModelMetricsRepository, close_db, get_db, ping_db


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify MongoDB Atlas connectivity safely.")
    parser.add_argument(
        "--roundtrip",
        action="store_true",
        help="Perform a temporary save -> retrieve -> cleanup test (leaves zero fake data).",
    )
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        result = ping_db(app)
        if not result["connected"]:
            print(f"[FAILED] Status: {result['status']}")
            print(f"Database: {result['database']}")
            print(f"Reason: {result.get('error', 'Unknown error')}")
            close_db(app)
            return 1

        print(f"[OK] Connected to MongoDB Atlas database: {result['database']}")
        print(f"Ping latency: {result['latency_ms']} ms")
        print(f"Collections ready: {result['collections_ready']}")
        print(f"Verified collections: {', '.join(result['existing_collections'])}")

        if args.roundtrip:
            repo = ModelMetricsRepository(get_db(app))
            temp_version = f"__connection_test_{uuid.uuid4().hex[:8]}"
            try:
                repo.record_metrics(
                    model_version=temp_version,
                    evaluation_metrics={"smoke_test": True},
                    dataset_info={"source": "safe_roundtrip_check"},
                )
                fetched = repo.get_by_version(temp_version)
                if not fetched or fetched.get("model_version") != temp_version:
                    print("[FAILED] Temporary test record could not be retrieved.")
                    return 2
                print("[OK] Round-trip write & retrieve verified successfully.")
            finally:
                # Delete ONLY the exact temporary document created above
                get_db(app).model_metrics.delete_one({"model_version": temp_version})
                print("[OK] Temporary test record cleaned up.")

        close_db(app)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
