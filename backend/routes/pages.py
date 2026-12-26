"""Page routes that serve frontend Jinja2 templates.

Note: In this UI phase, all routes render templates powered by isolated
client-side mock preview data (frontend/static/js/mock-data.js).
Authentication, MongoDB persistence, and ML inference are not connected yet.
"""

from flask import Blueprint, current_app, render_template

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
    """Seller registration page (UI preview)."""
    return render_template("auth/register.html", frontend_config=_frontend_config())


@pages_bp.get("/login")
def login():
    """Seller login page (UI preview)."""
    return render_template("auth/login.html", frontend_config=_frontend_config())


@pages_bp.get("/dashboard")
def dashboard():
    """Main seller SaaS dashboard (UI preview)."""
    return render_template(
        "dashboard.html",
        frontend_config=_frontend_config(),
        active_page="dashboard",
        page_title="Dashboard",
    )


@pages_bp.get("/orders")
def orders():
    """Order management & CSV upload page (UI preview)."""
    return render_template(
        "orders.html",
        frontend_config=_frontend_config(),
        active_page="orders",
        page_title="Order Management",
    )


@pages_bp.get("/predict")
def predict():
    """Pre-shipment RTO risk prediction page (UI preview)."""
    return render_template(
        "predict.html",
        frontend_config=_frontend_config(),
        active_page="predict",
        page_title="RTO Prediction",
    )


@pages_bp.get("/analytics")
def analytics():
    """Deep analytics & pincode heatmap page (UI preview)."""
    return render_template(
        "analytics.html",
        frontend_config=_frontend_config(),
        active_page="analytics",
        page_title="Analytics",
    )


@pages_bp.get("/interventions")
def interventions():
    """High-risk intervention & manual review queue (UI preview)."""
    return render_template(
        "interventions.html",
        frontend_config=_frontend_config(),
        active_page="interventions",
        page_title="Interventions",
    )


@pages_bp.get("/settings")
def settings():
    """Seller profile, notifications & business settings (UI preview)."""
    return render_template(
        "settings.html",
        frontend_config=_frontend_config(),
        active_page="settings",
        page_title="Settings",
    )
