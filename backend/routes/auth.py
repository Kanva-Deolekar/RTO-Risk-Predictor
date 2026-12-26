"""Authentication REST API endpoints (register, login, logout, current user)."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, request
from pymongo.errors import PyMongoError

from backend.database import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    DuplicateUserError,
    UsersRepository,
    ValidationError,
)
from backend.database.validators import verify_password
from backend.utils.auth import (
    clear_user_session,
    create_user_session,
    get_current_seller_id,
    login_required_api,
)
from backend.utils.responses import error_response, success_response

auth_bp = Blueprint("auth", __name__)


def serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    """Serialize a seller document safely, never exposing password_hash."""
    created_at = user.get("created_at")
    updated_at = user.get("updated_at")
    return {
        "seller_id": str(user["_id"]),
        "business_name": user.get("business_name", ""),
        "owner_name": user.get("owner_name", ""),
        "email": user.get("email", ""),
        "phone": user.get("phone", ""),
        "gstin": user.get("gstin", ""),
        "dispatch_city": user.get("dispatch_city", ""),
        "role": user.get("role", "seller"),
        "is_active": bool(user.get("is_active", True)),
        "created_at": created_at.isoformat() if hasattr(created_at, "isoformat") else None,
        "updated_at": updated_at.isoformat() if hasattr(updated_at, "isoformat") else None,
    }


def _get_json_body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@auth_bp.post("/register")
def register_seller():
    """Register a new seller account with securely hashed password."""
    body = _get_json_body()
    business_name = (body.get("business_name") or "").strip()
    email = (body.get("email") or "").strip()
    password = body.get("password") or ""
    confirm_password = body.get("confirm_password")
    phone = (body.get("phone") or "").strip() or None

    if not business_name or len(business_name) < 2:
        return error_response(
            message="Business name must be at least 2 characters long.",
            errors={"business_name": "Required (min 2 characters)."},
            status_code=400,
        )
    if not email:
        return error_response(
            message="Email address is required.",
            errors={"email": "Required."},
            status_code=400,
        )
    if not password or len(password) < 8:
        return error_response(
            message="Password must be at least 8 characters long.",
            errors={"password": "Minimum 8 characters required."},
            status_code=400,
        )
    if confirm_password is not None and password != confirm_password:
        return error_response(
            message="Passwords do not match.",
            errors={"confirm_password": "Must match password."},
            status_code=400,
        )

    try:
        repo = UsersRepository()
        user = repo.create_user(
            business_name=business_name,
            email=email,
            password=password,
            phone=phone,
        )
    except ValidationError as exc:
        return error_response(message=str(exc), status_code=400)
    except DuplicateUserError as exc:
        return error_response(message=str(exc), status_code=409)
    except (DatabaseConfigError, DatabaseUnavailableError):
        return error_response(
            message="Database service is currently unavailable. Please try again shortly.",
            status_code=503,
        )
    except PyMongoError:
        return error_response(
            message="Could not complete registration due to a database error.",
            status_code=503,
        )

    create_user_session(user, remember=False)
    return success_response(
        data={"seller": serialize_user(user)},
        message="Seller account registered successfully.",
        status_code=201,
    )


@auth_bp.post("/login")
def login_seller():
    """Authenticate an existing seller and establish a secure signed session."""
    body = _get_json_body()
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    remember = bool(body.get("remember", False))

    if not email or not password:
        return error_response(
            message="Email and password are required.",
            status_code=400,
        )

    try:
        repo = UsersRepository()
        user = repo.get_by_email(email, include_password_hash=True)
    except (DatabaseConfigError, DatabaseUnavailableError):
        return error_response(
            message="Database service is currently unavailable. Please try again shortly.",
            status_code=503,
        )
    except PyMongoError:
        return error_response(
            message="Could not verify credentials due to a database error.",
            status_code=503,
        )

    if not user or not verify_password(user.get("password_hash", ""), password):
        return error_response(
            message="Invalid email or password.",
            status_code=401,
        )

    if not user.get("is_active", True):
        return error_response(
            message="This seller account is currently inactive.",
            status_code=403,
        )

    create_user_session(user, remember=remember)
    return success_response(
        data={"seller": serialize_user(user)},
        message="Login successful.",
        status_code=200,
    )


@auth_bp.post("/logout")
def logout_seller():
    """Clear the authenticated seller session."""
    clear_user_session()
    return success_response(data=None, message="Logged out successfully.", status_code=200)


@auth_bp.get("/me")
@login_required_api
def get_me():
    """Return the currently authenticated seller's profile."""
    seller_id = get_current_seller_id()
    try:
        repo = UsersRepository()
        user = repo.get_by_id(seller_id)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response(
            message="Database service is currently unavailable.",
            status_code=503,
        )

    if not user:
        clear_user_session()
        return error_response(message="Session user no longer exists.", status_code=401)

    return success_response(
        data={"seller": serialize_user(user)},
        message="Authenticated seller profile retrieved.",
    )
