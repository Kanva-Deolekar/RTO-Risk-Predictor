"""Application factory and blueprint registration for the Flask backend."""

from pathlib import Path
from flask import Flask, request
from config.settings import get_config
from backend.database import init_db
from backend.routes.auth import auth_bp
from backend.routes.dashboard import dashboard_bp
from backend.routes.health import health_bp
from backend.routes.orders import orders_bp
from backend.routes.pages import pages_bp
from backend.routes.profile import profile_bp
from backend.utils.responses import error_response

BASE_DIR = Path(__file__).resolve().parent.parent


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask application instance.

    Initializes MongoDB Atlas connection pooling and registers all page,
    authentication, profile, health, and dashboard API blueprints.
    ML model loading and WhatsApp Cloud API remain deferred to later phases.
    """
    config_class = get_config(config_name)

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "frontend" / "templates"),
        static_folder=str(BASE_DIR / "frontend" / "static"),
        static_url_path="/static",
    )
    app.config.from_object(config_class)

    # Initialize reusable MongoDB client container (safe if URI is unset or offline)
    if app.config.get("MONGODB_AUTO_INIT", True):
        init_db(app, eager_ping=False)

    # Register blueprints
    api_prefix = app.config["API_PREFIX"].rstrip("/")
    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp, url_prefix=api_prefix)
    app.register_blueprint(auth_bp, url_prefix=f"{api_prefix}/auth")
    app.register_blueprint(profile_bp, url_prefix=api_prefix)
    app.register_blueprint(dashboard_bp, url_prefix=api_prefix)
    app.register_blueprint(orders_bp, url_prefix=api_prefix)

    register_error_handlers(app)

    return app


def register_error_handlers(app: Flask) -> None:
    """Register consistent JSON error handlers for API routes."""

    @app.errorhandler(404)
    def handle_not_found(_error):
        if request.path.startswith(app.config["API_PREFIX"]):
            return error_response("Requested API endpoint was not found.", status_code=404)
        return ("Page not found", 404)

    @app.errorhandler(500)
    def handle_internal_error(_error):
        if request.path.startswith(app.config["API_PREFIX"]):
            return error_response("An unexpected internal server error occurred.", status_code=500)
        return ("Internal server error", 500)
