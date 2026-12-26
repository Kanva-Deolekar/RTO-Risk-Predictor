"""Page routes serving public, auth, and session-protected dashboard templates."""

from flask import Blueprint, current_app, redirect, render_template, url_for

from backend.utils.auth import (
    get_current_seller_id,
    get_session_seller_summary,
    login_required_page,
)

pages_bp = Blueprint("pages", __name__)


def _frontend_config() -> dict:
    return {
        "appName": current_app.config["APP_NAME"],
        "appVersion": current_app.config["APP_VERSION"],
        "apiPrefix": current_app.config["API_PREFIX"],
        "previewMode": True,
    }


@pages_bp.get("/")
def landing():
    """Public landing page."""
    return render_template("landing.html", frontend_config=_frontend_config())


@pages_bp.get("/register")
def register():
    """Seller registration page (redirects to dashboard if already authenticated)."""
    if get_current_seller_id():
        return redirect(url_for("pages.dashboard"))
    return render_template("auth/register.html", frontend_config=_frontend_config())


@pages_bp.get("/login")
def login():
    """Seller login page (redirects to dashboard if already authenticated)."""
    if get_current_seller_id():
        return redirect(url_for("pages.dashboard"))
    return render_template("auth/login.html", frontend_config=_frontend_config())


@pages_bp.get("/dashboard")
@login_required_page
def dashboard():
    """Protected main seller dashboard."""
    return render_template(
        "dashboard.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="dashboard",
        page_title="Dashboard",
    )


@pages_bp.get("/orders")
@login_required_page
def orders():
    """Protected order management & CSV upload page."""
    return render_template(
        "orders.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="orders",
        page_title="Order Management",
    )


@pages_bp.get("/predict")
@login_required_page
def predict():
    """Protected pre-shipment RTO risk prediction page (ML not connected yet)."""
    return render_template(
        "predict.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="predict",
        page_title="RTO Prediction",
    )


@pages_bp.get("/analytics")
@login_required_page
def analytics():
    """Protected analytics & pincode heatmap page."""
    return render_template(
        "analytics.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="analytics",
        page_title="Analytics",
    )


@pages_bp.get("/interventions")
@login_required_page
def interventions():
    """Protected high-risk intervention & manual review queue."""
    return render_template(
        "interventions.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="interventions",
        page_title="Interventions",
    )


@pages_bp.get("/settings")
@login_required_page
def settings():
    """Protected seller profile, notifications & business settings."""
    return render_template(
        "settings.html",
        frontend_config=_frontend_config(),
        current_seller=get_session_seller_summary(),
        active_page="settings",
        page_title="Settings",
    )
