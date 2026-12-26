"""Centralized MongoDB Atlas connection manager using PyMongo.

Guarantees:
- Reads MONGODB_URI and DB_NAME exclusively from Flask config / environment.
- Reuses a single MongoClient instance per Flask app for connection pooling.
- Never exposes connection URIs, usernames, or passwords in errors or API responses.
- Never deletes existing collections or documents.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from flask import Flask, current_app
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database
from pymongo.errors import (
    ConfigurationError,
    ConnectionFailure,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

from backend.database.errors import (
    DatabaseConfigError,
    DatabaseUnavailableError,
)

logger = logging.getLogger(__name__)

REQUIRED_COLLECTIONS: tuple[str, ...] = (
    "users",
    "orders",
    "customers",
    "predictions",
    "interventions",
    "model_metrics",
)

MONGO_EXT_KEY = "mongo_db"


def _build_client(app: Flask) -> MongoClient:
    """Create a pooled PyMongo MongoClient with safe timeouts and Atlas TLS CA bundle."""
    uri = (app.config.get("MONGODB_URI") or "").strip()
    if not uri:
        raise DatabaseConfigError("MONGODB_URI environment variable is not configured.")

    kwargs: dict[str, Any] = {
        "serverSelectionTimeoutMS": app.config.get("MONGODB_SERVER_SELECTION_TIMEOUT_MS", 5000),
        "connectTimeoutMS": app.config.get("MONGODB_CONNECT_TIMEOUT_MS", 5000),
        "socketTimeoutMS": app.config.get("MONGODB_SOCKET_TIMEOUT_MS", 10000),
        "retryWrites": True,
        "appName": "rto-risk-predictor",
    }

    # Use certifi CA bundle when available for reliable TLS on Windows + Atlas SRV
    if uri.startswith("mongodb+srv://") or "tls=true" in uri.lower():
        try:
            import certifi

            kwargs["tlsCAFile"] = certifi.where()
        except ImportError:
            pass

    try:
        return MongoClient(uri, **kwargs)
    except (ConfigurationError, ValueError) as exc:
        logger.error("Invalid MongoDB connection configuration.")
        raise DatabaseConfigError("MongoDB connection URI configuration is invalid.") from exc


def ensure_collections_and_indexes(db: Database) -> list[str]:
    """Ensure required collections and indexes exist without modifying or deleting data."""
    existing = set(db.list_collection_names())
    created: list[str] = []

    for name in REQUIRED_COLLECTIONS:
        if name not in existing:
            try:
                db.create_collection(name)
                created.append(name)
            except OperationFailure:
                # Safe if another worker created the collection concurrently
                pass

    # Users: unique lowercase email
    db.users.create_index([("email", ASCENDING)], unique=True, name="uq_users_email")

    # Orders: unique (seller_id, order_id) + efficient seller queries
    db.orders.create_index(
        [("seller_id", ASCENDING), ("order_id", ASCENDING)],
        unique=True,
        name="uq_orders_seller_order_id",
    )
    db.orders.create_index(
        [("seller_id", ASCENDING), ("order_timestamp", DESCENDING)],
        name="idx_orders_seller_timestamp",
    )
    db.orders.create_index(
        [("seller_id", ASCENDING), ("delivery_pincode", ASCENDING)],
        name="idx_orders_seller_pincode",
    )
    db.orders.create_index(
        [("seller_id", ASCENDING), ("actual_outcome", ASCENDING)],
        name="idx_orders_seller_outcome",
    )

    # Customers: unique (seller_id, customer_id)
    db.customers.create_index(
        [("seller_id", ASCENDING), ("customer_id", ASCENDING)],
        unique=True,
        name="uq_customers_seller_customer_id",
    )

    # Predictions: seller isolation + lookup by order_id and timestamp
    db.predictions.create_index(
        [("seller_id", ASCENDING), ("order_id", ASCENDING), ("prediction_timestamp", DESCENDING)],
        name="idx_predictions_seller_order_time",
    )
    db.predictions.create_index(
        [("seller_id", ASCENDING), ("risk_category", ASCENDING)],
        name="idx_predictions_seller_risk",
    )

    # Interventions: seller isolation + order lookup + status filtering
    db.interventions.create_index(
        [("seller_id", ASCENDING), ("order_id", ASCENDING)],
        name="idx_interventions_seller_order",
    )
    db.interventions.create_index(
        [("seller_id", ASCENDING), ("action_status", ASCENDING), ("intervention_timestamp", DESCENDING)],
        name="idx_interventions_seller_status_time",
    )

    # Model metrics: unique version + chronological lookup
    db.model_metrics.create_index(
        [("model_version", ASCENDING)],
        unique=True,
        name="uq_model_metrics_version",
    )
    db.model_metrics.create_index(
        [("training_date", DESCENDING)],
        name="idx_model_metrics_training_date",
    )

    return created


def init_db(app: Flask, *, eager_ping: bool = True) -> dict[str, Any]:
    """Attach a reusable MongoDB client container to the Flask app.

    Does not crash the Flask server if MongoDB Atlas is temporarily unreachable
    or if MONGODB_URI is not configured yet; instead records safe status metadata.
    """
    state: dict[str, Any] = {
        "client": None,
        "db": None,
        "db_name": app.config.get("DB_NAME", "rto_predictor"),
        "initialized": False,
        "indexes_ready": False,
        "last_error": None,
    }
    app.extensions[MONGO_EXT_KEY] = state

    if not app.config.get("MONGODB_URI"):
        state["last_error"] = "not_configured"
        logger.warning("MONGODB_URI is not set; MongoDB Atlas integration is inactive.")
        return state

    try:
        client = _build_client(app)
        db = client[state["db_name"]]
        state["client"] = client
        state["db"] = db
        state["initialized"] = True

        if eager_ping:
            client.admin.command("ping")
            ensure_collections_and_indexes(db)
            state["indexes_ready"] = True
            logger.info("Connected to MongoDB Atlas database '%s'.", state["db_name"])
    except DatabaseConfigError:
        state["last_error"] = "invalid_configuration"
    except (ServerSelectionTimeoutError, ConnectionFailure):
        state["last_error"] = "connection_failed"
        logger.warning("MongoDB Atlas ping failed during startup (network or URI issue).")
    except OperationFailure:
        state["last_error"] = "authentication_or_permission_error"
        logger.warning("MongoDB Atlas authentication or permission failure during startup.")
    except PyMongoError:
        state["last_error"] = "database_error"
        logger.warning("Unexpected MongoDB error during startup.")

    return state


def get_client(app: Flask | None = None) -> MongoClient:
    """Return the reusable MongoClient, initializing lazily if needed."""
    target_app = app or current_app
    state = target_app.extensions.get(MONGO_EXT_KEY)
    if state is None:
        state = init_db(target_app, eager_ping=False)

    if state["client"] is None:
        if state["last_error"] == "not_configured" or not target_app.config.get("MONGODB_URI"):
            raise DatabaseConfigError("MONGODB_URI environment variable is not configured.")
        client = _build_client(target_app)
        state["client"] = client
        state["db"] = client[state["db_name"]]
        state["initialized"] = True

    return state["client"]


def get_db(app: Flask | None = None) -> Database:
    """Return the active PyMongo Database instance."""
    target_app = app or current_app
    get_client(target_app)
    state = target_app.extensions[MONGO_EXT_KEY]
    return state["db"]


def ping_db(app: Flask | None = None) -> dict[str, Any]:
    """Verify MongoDB Atlas connectivity with a ping command.

    Returns a credential-free status dictionary suitable for health-check APIs.
    """
    target_app = app or current_app
    db_name = target_app.config.get("DB_NAME", "rto_predictor")

    if not target_app.config.get("MONGODB_URI"):
        return {
            "connected": False,
            "status": "not_configured",
            "database": db_name,
            "error": "MONGODB_URI environment variable is not configured.",
        }

    start = time.perf_counter()
    try:
        client = get_client(target_app)
        db = client[db_name]
        client.admin.command("ping")
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        state = target_app.extensions[MONGO_EXT_KEY]
        if not state.get("indexes_ready"):
            ensure_collections_and_indexes(db)
            state["indexes_ready"] = True
        state["last_error"] = None

        existing_collections = sorted(db.list_collection_names())
        missing = [c for c in REQUIRED_COLLECTIONS if c not in existing_collections]

        return {
            "connected": True,
            "status": "connected",
            "database": db_name,
            "latency_ms": latency_ms,
            "collections_ready": len(missing) == 0,
            "required_collections": list(REQUIRED_COLLECTIONS),
            "existing_collections": [c for c in existing_collections if c in REQUIRED_COLLECTIONS],
        }
    except DatabaseConfigError:
        return {
            "connected": False,
            "status": "invalid_configuration",
            "database": db_name,
            "error": "MongoDB connection configuration is invalid.",
        }
    except OperationFailure:
        return {
            "connected": False,
            "status": "auth_error",
            "database": db_name,
            "error": "MongoDB authentication or authorization failed.",
        }
    except (ServerSelectionTimeoutError, ConnectionFailure):
        return {
            "connected": False,
            "status": "unreachable",
            "database": db_name,
            "error": "Unable to reach MongoDB Atlas cluster.",
        }
    except PyMongoError:
        return {
            "connected": False,
            "status": "error",
            "database": db_name,
            "error": "Database connectivity check failed.",
        }


def close_db(app: Flask | None = None) -> None:
    """Close the pooled MongoClient cleanly (e.g., on shutdown or in tests)."""
    target_app = app or current_app
    state = target_app.extensions.get(MONGO_EXT_KEY)
    if state and state.get("client") is not None:
        state["client"].close()
        state["client"] = None
        state["db"] = None
        state["initialized"] = False
        state["indexes_ready"] = False
