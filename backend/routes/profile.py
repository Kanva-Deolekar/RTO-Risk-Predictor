"""Seller profile retrieval and update REST API endpoints."""

from __future__ import annotations

from flask import Blueprint, request, session
from pymongo.errors import PyMongoError

from backend.database import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    UsersRepository,
    ValidationError,
)
from backend.routes.auth import serialize_user
from backend.utils.auth import (
    SESSION_BUSINESS_NAME,
    get_current_seller_id,
    login_required_api,
)
from backend.utils.responses import error_response, success_response

profile_bp = Blueprint("profile", __name__)


@profile_bp.get("/profile")
@login_required_api
def get_profile():
    """Retrieve the authenticated seller's own profile (never another seller's)."""
    seller_id = get_current_seller_id()
    try:
        user = UsersRepository().get_by_id(seller_id)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response(
            message="Database service is currently unavailable.",
            status_code=503,
        )

    if not user:
        return error_response(message="Seller profile not found.", status_code=404)

    return success_response(
        data={"profile": serialize_user(user)},
        message="Seller profile retrieved.",
    )


@profile_bp.route("/profile", methods=["PUT", "PATCH"])
@login_required_api
def update_profile():
    """Update allowed fields on the authenticated seller's own profile."""
    seller_id = get_current_seller_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return error_response(message="Request body must be a non-empty JSON object.", status_code=400)

    # Explicitly disallow changing sensitive fields via profile update
    blocked_fields = {"password", "password_hash", "role", "email", "_id", "seller_id", "is_active"}
    attempted_blocked = blocked_fields.intersection(body.keys())
    if attempted_blocked:
        return error_response(
            message="Attempted to update restricted fields.",
            errors={"restricted_fields": sorted(attempted_blocked)},
            status_code=400,
        )

    try:
        updated = UsersRepository().update_profile(seller_id, body)
    except ValidationError as exc:
        return error_response(message=str(exc), status_code=400)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response(
            message="Database service is currently unavailable.",
            status_code=503,
        )

    if not updated:
        return error_response(message="Seller profile not found.", status_code=404)

    # Keep session display name in sync
    if updated.get("business_name"):
        session[SESSION_BUSINESS_NAME] = updated["business_name"]

    return success_response(
        data={"profile": serialize_user(updated)},
        message="Seller profile updated successfully.",
    )
