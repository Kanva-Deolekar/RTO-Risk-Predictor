"""Seller-isolated dashboard summary REST API endpoint."""

from __future__ import annotations

from flask import Blueprint
from pymongo.errors import PyMongoError

from backend.database import (
    DatabaseConfigError,
    DatabaseUnavailableError,
    InterventionsRepository,
    OrdersRepository,
    PredictionsRepository,
)
from backend.utils.auth import get_current_seller_id, login_required_api
from backend.utils.responses import error_response, success_response

dashboard_bp = Blueprint("dashboard_api", __name__)


@dashboard_bp.get("/dashboard/summary")
@login_required_api
def get_dashboard_summary():
    """Return real seller-scoped order, RTO, prediction, and intervention counts.

    Returns zeroed metrics when a newly registered seller has no records yet
    (never returns fabricated or cross-seller data).
    """
    seller_id = get_current_seller_id()

    try:
        orders = OrdersRepository().list_orders(seller_id, limit=500)
        high_risk_predictions = PredictionsRepository().list_predictions(
            seller_id, risk_category="high", limit=500
        )
        pending_interventions = InterventionsRepository().list_interventions(
            seller_id, action_status="pending", limit=500
        )
    except (DatabaseConfigError, DatabaseUnavailableError, PyMongoError):
        return error_response(
            message="Database service is currently unavailable.",
            status_code=503,
        )

    total_orders = len(orders)
    delivered_orders = sum(1 for o in orders if o.get("actual_outcome") == "delivered")
    rto_orders = sum(1 for o in orders if o.get("actual_outcome") == "rto")
    rto_rate = round((rto_orders / total_orders) * 100, 2) if total_orders > 0 else 0.0
    total_order_value = round(sum(float(o.get("order_value", 0)) for o in orders), 2)

    summary = {
        "seller_id": seller_id,
        "total_orders": total_orders,
        "delivered_orders": delivered_orders,
        "rto_orders": rto_orders,
        "rto_rate": rto_rate,
        "high_risk_orders": len(high_risk_predictions),
        "pending_interventions": len(pending_interventions),
        "total_order_value": total_order_value,
    }
    return success_response(
        data=summary,
        message="Dashboard summary retrieved.",
    )
