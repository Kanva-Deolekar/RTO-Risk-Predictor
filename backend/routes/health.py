"""Health-check and database connectivity API endpoints.

Never exposes MONGODB_URI, usernames, passwords, or raw driver stack traces.
"""

from datetime import datetime, timezone
from flask import Blueprint, current_app
from backend.database import ping_db
from backend.utils.responses import error_response, success_response

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def get_health():
    """Return overall application readiness without exposing secrets."""
    db_state = current_app.extensions.get("mongo_db", {})
    if not current_app.config.get("MONGODB_URI"):
        db_status = "not_configured"
    elif db_state.get("initialized") and db_state.get("last_error") is None:
        db_status = "configured"
    else:
        db_status = db_state.get("last_error") or "not_initialized"

    payload = {
        "application": current_app.config["APP_NAME"],
        "version": current_app.config["APP_VERSION"],
        "environment": current_app.config["ENV_NAME"],
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "modules": {
            "database": db_status,
            "database_name": current_app.config.get("DB_NAME"),
            "ml_model": "not_loaded",
            "whatsapp_api": "not_configured",
        },
    }
    return success_response(data=payload, message="Service is running.")


@health_bp.get("/health/db")
def get_db_health():
    """Run a live MongoDB Atlas ping and return credential-free health status."""
    result = ping_db(current_app)
    result["timestamp"] = datetime.now(timezone.utc).isoformat()

    if result["connected"]:
        return success_response(
            data=result,
            message="MongoDB Atlas connection is healthy.",
            status_code=200,
        )

    return error_response(
        message=result.get("error", "MongoDB Atlas is unavailable."),
        errors={
            "status": result["status"],
            "database": result["database"],
            "timestamp": result["timestamp"],
        },
        status_code=503,
    )
