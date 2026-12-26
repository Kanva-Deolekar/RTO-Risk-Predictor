"""Standardized JSON response helpers for all API endpoints."""

from typing import Any
from flask import jsonify


def success_response(
    data: Any = None,
    message: str = "Success",
    status_code: int = 200,
):
    """Return a consistent JSON success envelope."""
    body = {
        "success": True,
        "message": message,
        "data": data,
    }
    return jsonify(body), status_code


def error_response(
    message: str = "An error occurred.",
    errors: Any = None,
    status_code: int = 400,
):
    """Return a consistent JSON error envelope."""
    body = {
        "success": False,
        "message": message,
        "errors": errors,
    }
    return jsonify(body), status_code
