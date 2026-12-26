"""Order management & historical CSV upload REST API endpoints.

All endpoints require an authenticated seller session and strictly isolate
records by session seller_id.
"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, request
from pymongo.errors import PyMongoError

from backend.database import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    DuplicateOrderError,
    OrdersRepository,
    ValidationError,
)
from backend.services.csv_importer import REQUIRED_COLUMNS, import_orders_from_csv
from backend.utils.auth import get_current_seller_id, login_required_api
from backend.utils.responses import error_response, success_response

orders_bp = Blueprint("orders_api", __name__)

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB


def serialize_order(doc: dict[str, Any]) -> dict[str, Any]:
    """Convert a MongoDB order document into a JSON-safe dictionary."""

    def _iso(val):
        return val.isoformat() if hasattr(val, "isoformat") else val

    return {
        "id": str(doc["_id"]) if "_id" in doc else None,
        "order_id": doc.get("order_id", ""),
        "seller_id": doc.get("seller_id", ""),
        "customer_id": doc.get("customer_id", ""),
        "customer_name": doc.get("customer_name", ""),
        "customer_phone": doc.get("customer_phone", ""),
        "delivery_pincode": doc.get("delivery_pincode", ""),
        "order_value": doc.get("order_value", 0.0),
        "payment_mode": doc.get("payment_mode", ""),
        "product_category": doc.get("product_category", ""),
        "order_timestamp": _iso(doc.get("order_timestamp")),
        "previous_order_count": doc.get("previous_order_count", 0),
        "previous_rto_count": doc.get("previous_rto_count", 0),
        "actual_outcome": doc.get("actual_outcome", "pending"),
        "created_at": _iso(doc.get("created_at")),
        "updated_at": _iso(doc.get("updated_at")),
    }


def _to_number(raw: Any, field: str, cast_fn):
    if raw is None or raw == "":
        raise ValidationError(f"'{field}' is required.")
    try:
        return cast_fn(raw)
    except (ValueError, TypeError) as exc:
        raise ValidationError(f"'{field}' must be a valid number.") from exc


@orders_bp.get("/orders")
@login_required_api
def list_orders():
    """List authenticated seller's orders with optional search and filters."""
    seller_id = get_current_seller_id()
    search = request.args.get("q") or request.args.get("search")
    payment_mode = request.args.get("payment_mode")
    status = request.args.get("status") or request.args.get("actual_outcome")
    pincode = request.args.get("pincode") or request.args.get("delivery_pincode")
    limit_param = request.args.get("limit", "200")

    try:
        limit = int(limit_param)
    except ValueError:
        limit = 200

    try:
        docs = OrdersRepository().list_orders(
            seller_id,
            search=search,
            payment_mode=payment_mode or None,
            actual_outcome=status or None,
            delivery_pincode=pincode or None,
            limit=limit,
        )
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response("Database service is currently unavailable.", status_code=503)

    return success_response(
        data={
            "orders": [serialize_order(d) for d in docs],
            "count": len(docs),
        },
        message="Orders retrieved successfully.",
    )


@orders_bp.post("/orders")
@login_required_api
def create_order():
    """Manually create a new order owned by the authenticated seller."""
    seller_id = get_current_seller_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error_response("Request body must be a JSON object.", status_code=400)

    try:
        order_value = _to_number(
            body.get("order_value", body.get("order_amount")),
            "order_value",
            float,
        )
        prev_orders = int(body.get("previous_order_count", 0) or 0)
        prev_rtos = int(body.get("previous_rto_count", 0) or 0)

        # seller_id is ALWAYS taken from the authenticated session, never from request body
        doc = OrdersRepository().create_order(
            order_id=body.get("order_id", ""),
            seller_id=seller_id,
            customer_id=body.get("customer_id", ""),
            customer_name=body.get("customer_name", ""),
            customer_phone=body.get("customer_phone", ""),
            delivery_pincode=body.get("delivery_pincode", ""),
            order_value=order_value,
            payment_mode=body.get("payment_mode", ""),
            product_category=body.get("product_category", ""),
            order_timestamp=body.get("order_timestamp") or None,
            previous_order_count=prev_orders,
            previous_rto_count=prev_rtos,
            actual_outcome=(body.get("actual_outcome") or "pending").lower(),
        )
    except (ValueError, TypeError):
        return error_response(
            "Numeric fields ('order_value', 'previous_order_count', 'previous_rto_count') must be valid numbers.",
            status_code=400,
        )
    except ValidationError as exc:
        return error_response(str(exc), status_code=400)
    except DuplicateOrderError as exc:
        return error_response(str(exc), status_code=409)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response("Database service is currently unavailable.", status_code=503)

    return success_response(
        data={"order": serialize_order(doc)},
        message="Order created successfully.",
        status_code=201,
    )


@orders_bp.get("/orders/<order_id>")
@login_required_api
def get_order_detail(order_id: str):
    """Retrieve a single order owned by the authenticated seller."""
    seller_id = get_current_seller_id()
    try:
        doc = OrdersRepository().get_order(seller_id, order_id)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response("Database service is currently unavailable.", status_code=503)

    if not doc:
        return error_response("Order not found.", status_code=404)

    return success_response(
        data={"order": serialize_order(doc)},
        message="Order retrieved successfully.",
    )


@orders_bp.route("/orders/<order_id>", methods=["PUT", "PATCH"])
@login_required_api
def update_order(order_id: str):
    """Update permitted fields on an authenticated seller's order."""
    seller_id = get_current_seller_id()
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return error_response("Request body must be a non-empty JSON object.", status_code=400)

    blocked = {"seller_id", "order_id", "_id", "created_at"}
    attempted_blocked = blocked.intersection(body.keys())
    if attempted_blocked:
        return error_response(
            message="Attempted to modify immutable order fields.",
            errors={"restricted_fields": sorted(attempted_blocked)},
            status_code=400,
        )

    updates = dict(body)
    if "order_amount" in updates and "order_value" not in updates:
        updates["order_value"] = updates.pop("order_amount")

    try:
        if "order_value" in updates:
            updates["order_value"] = float(updates["order_value"])
        if "previous_order_count" in updates:
            updates["previous_order_count"] = int(updates["previous_order_count"])
        if "previous_rto_count" in updates:
            updates["previous_rto_count"] = int(updates["previous_rto_count"])

        updated = OrdersRepository().update_order(seller_id, order_id, updates)
    except (ValueError, TypeError):
        return error_response("Numeric order fields must be valid numbers.", status_code=400)
    except ValidationError as exc:
        return error_response(str(exc), status_code=400)
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response("Database service is currently unavailable.", status_code=503)

    if not updated:
        return error_response("Order not found.", status_code=404)

    return success_response(
        data={"order": serialize_order(updated)},
        message="Order updated successfully.",
    )


@orders_bp.post("/orders/upload-csv")
@login_required_api
def upload_orders_csv():
    """Validate and import historical seller orders from an uploaded CSV file."""
    seller_id = get_current_seller_id()

    if "file" not in request.files:
        return error_response("No CSV file uploaded (expected form field 'file').", status_code=400)

    uploaded = request.files["file"]
    filename = (uploaded.filename or "").strip()
    if not filename or not filename.lower().endswith(".csv"):
        return error_response("Only .csv files are accepted.", status_code=400)

    raw_bytes = uploaded.read(MAX_CSV_BYTES + 1)
    if len(raw_bytes) > MAX_CSV_BYTES:
        return error_response("CSV file exceeds the 10 MB size limit.", status_code=400)

    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            csv_text = raw_bytes.decode("latin-1")
        except UnicodeDecodeError:
            return error_response("Could not decode CSV file text encoding.", status_code=400)

    try:
        summary = import_orders_from_csv(
            seller_id=seller_id,
            csv_text=csv_text,
            orders_repo=OrdersRepository(),
        )
    except ValidationError as exc:
        return error_response(
            message=str(exc),
            errors={"required_columns": list(REQUIRED_COLUMNS)},
            status_code=400,
        )
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response("Database service is currently unavailable.", status_code=503)

    return success_response(
        data=summary,
        message=f"CSV processed: {summary['success_count']} saved, {summary['failed_count']} failed.",
        status_code=200,
    )
