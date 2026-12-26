"""Session authentication helpers and route protection decorators."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import redirect, request, session, url_for

from backend.utils.responses import error_response

SESSION_SELLER_ID = "seller_id"
SESSION_EMAIL = "seller_email"
SESSION_BUSINESS_NAME = "business_name"
SESSION_ROLE = "role"


def create_user_session(user: dict[str, Any], *, remember: bool = False) -> None:
    """Reset any prior session and store minimal authenticated seller claims."""
    session.clear()
    session[SESSION_SELLER_ID] = str(user["_id"])
    session[SESSION_EMAIL] = user["email"]
    session[SESSION_BUSINESS_NAME] = user.get("business_name", "")
    session[SESSION_ROLE] = user.get("role", "seller")
    session.permanent = bool(remember)


def clear_user_session() -> None:
    """Clear the authenticated seller session."""
    session.clear()


def get_current_seller_id() -> str | None:
    """Return the authenticated seller's string ID from the session, or None."""
    seller_id = session.get(SESSION_SELLER_ID)
    return str(seller_id) if seller_id else None


def get_session_seller_summary() -> dict[str, str] | None:
    """Return lightweight seller display metadata for templates."""
    seller_id = get_current_seller_id()
    if not seller_id:
        return None
    business_name = session.get(SESSION_BUSINESS_NAME) or "Seller"
    parts = [p for p in business_name.split() if p]
    if len(parts) >= 2:
        initials = (parts[0][0] + parts[1][0]).upper()
    elif parts:
        initials = parts[0][:2].upper()
    else:
        initials = "SR"
    return {
        "seller_id": seller_id,
        "email": session.get(SESSION_EMAIL, ""),
        "business_name": business_name,
        "role": session.get(SESSION_ROLE, "seller"),
        "initials": initials,
    }


def login_required_api(view: Callable) -> Callable:
    """Protect JSON API endpoints; returns 401 when unauthenticated."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_seller_id():
            return error_response(
                message="Authentication required. Please log in.",
                status_code=401,
            )
        return view(*args, **kwargs)

    return wrapped


def login_required_page(view: Callable) -> Callable:
    """Protect HTML dashboard pages; redirects unauthenticated visitors to /login."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_seller_id():
            next_path = request.path
            return redirect(url_for("pages.login", next=next_path))
        return view(*args, **kwargs)

    return wrapped
