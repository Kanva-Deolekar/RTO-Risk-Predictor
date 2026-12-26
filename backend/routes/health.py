"""Health-check and application readiness API endpoint."""

from datetime import datetime, timezone
from flask import Blueprint, current_app
from backend.utils.responses import success_response

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def get_health():
    """Return current service status without connecting to DB or ML models."""
    payload = {
        "application": current_app.config["APP_NAME"],
        "version": current_app.config["APP_VERSION"],
        "environment": current_app.config["ENV_NAME"],
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "modules": {
            "database": "not_connected",
            "ml_model": "not_loaded",
            "whatsapp_api": "not_configured",
        },
    }
    return success_response(data=payload, message="Service is running.")
