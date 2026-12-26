"""Reusable inference wrapper loading the saved preprocessor and best RTO model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ml.pipelines.preprocessing import ALL_MODEL_INPUT_FEATURES

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent.parent / "artifacts"


def classify_risk(probability: float, *, low_max: float = 0.35, high_min: float = 0.65) -> str:
    """Map an RTO probability [0, 1] to low / medium / high risk category."""
    if probability < low_max:
        return "low"
    if probability >= high_min:
        return "high"
    return "medium"


class RTOPredictor:
    """Loads saved ML artifacts once and serves consistent pre-shipment predictions."""

    def __init__(self, artifacts_dir: str | Path = DEFAULT_ARTIFACTS_DIR) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self.model = None
        self.preprocessor = None
        self.metadata: dict[str, Any] = {}

    def is_available(self) -> bool:
        return (
            (self.artifacts_dir / "rto_model.joblib").exists()
            and (self.artifacts_dir / "preprocessor.joblib").exists()
            and (self.artifacts_dir / "model_metadata.json").exists()
        )

    def load(self) -> None:
        """Load trained model, fitted preprocessor, and metadata from disk."""
        if not self.is_available():
            raise FileNotFoundError(
                f"Trained model artifacts not found in '{self.artifacts_dir}'."
            )
        self.model = joblib.load(self.artifacts_dir / "rto_model.joblib")
        self.preprocessor = joblib.load(self.artifacts_dir / "preprocessor.joblib")
        self.metadata = json.loads(
            (self.artifacts_dir / "model_metadata.json").read_text(encoding="utf-8")
        )

    def predict(self, order_features: dict[str, Any]) -> dict[str, Any]:
        """Predict RTO probability and risk tier for a single order's features."""
        if self.model is None or self.preprocessor is None:
            self.load()

        row = {col: order_features.get(col) for col in ALL_MODEL_INPUT_FEATURES}
        df = pd.DataFrame([row])
        X = self.preprocessor.transform(df)
        prob = float(self.model.predict_proba(X)[0, 1])
        risk = classify_risk(prob)

        return {
            "rto_probability": round(prob, 4),
            "risk_category": risk,
            "model_version": self.metadata.get("model_version"),
            "selected_model": self.metadata.get("selected_model"),
            "production_ready": bool(self.metadata.get("production_ready", False)),
        }
