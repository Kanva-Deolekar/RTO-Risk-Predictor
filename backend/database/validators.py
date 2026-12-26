"""Application-level validation and normalization for all MongoDB collections."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from backend.database.errors import ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PINCODE_RE = re.compile(r"^[1-9][0-9]{5}$")

VALID_PAYMENT_MODES = frozenset({"COD", "Prepaid"})
VALID_ORDER_OUTCOMES = frozenset({"pending", "in_transit", "delivered", "rto", "cancelled"})
VALID_RISK_CATEGORIES = frozenset({"low", "medium", "high"})
VALID_ACTION_STATUSES = frozenset({"pending", "approved", "on_hold", "sent", "completed", "cancelled"})
VALID_CONFIRMATION_STATUSES = frozenset(
    {"unconfirmed", "awaiting_response", "confirmed", "rejected", "verified", "failed"}
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _require_non_empty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"'{field}' must be a non-empty string.")
    return value.strip()


def _require_datetime(value: Any, field: str, *, default_now: bool = True) -> datetime:
    if value is None and default_now:
        return utc_now()
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise ValidationError(f"'{field}' must be a valid ISO-8601 datetime.") from exc
    raise ValidationError(f"'{field}' must be a datetime or ISO-8601 string.")


def _require_non_negative_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"'{field}' must be a non-negative integer.")
    return value


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password securely using Werkzeug's PBKDF2/scrypt helper."""
    password = _require_non_empty_str(plain_password, "password")
    if len(password) < 8:
        raise ValidationError("'password' must be at least 8 characters long.")
    return generate_password_hash(password)


def verify_password(password_hash: str, plain_password: str) -> bool:
    """Verify a plain-text password against a stored password hash."""
    if not password_hash or not plain_password:
        return False
    return check_password_hash(password_hash, plain_password)


def build_user_doc(
    *,
    business_name: str,
    email: str,
    password: str | None = None,
    password_hash: str | None = None,
    role: str = "seller",
    phone: str | None = None,
) -> dict[str, Any]:
    """Build a validated document for the 'users' collection.

    Never stores plain-text passwords: callers must supply either `password`
    (which is hashed immediately) or an already-hashed `password_hash`.
    """
    clean_business = _require_non_empty_str(business_name, "business_name")
    clean_email = _require_non_empty_str(email, "email").lower()
    if not EMAIL_RE.match(clean_email):
        raise ValidationError("'email' must be a valid email address.")

    if password_hash:
        stored_hash = _require_non_empty_str(password_hash, "password_hash")
        if password is not None:
            raise ValidationError("Provide either 'password' or 'password_hash', not both.")
    elif password is not None:
        stored_hash = hash_password(password)
    else:
        raise ValidationError("A password or password_hash is required.")

    now = utc_now()
    doc: dict[str, Any] = {
        "business_name": clean_business,
        "email": clean_email,
        "password_hash": stored_hash,
        "role": _require_non_empty_str(role, "role").lower(),
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    if phone:
        doc["phone"] = str(phone).strip()
    return doc


def build_order_doc(
    *,
    order_id: str,
    seller_id: str,
    customer_id: str,
    order_value: float | int,
    payment_mode: str,
    product_category: str,
    delivery_pincode: str,
    order_timestamp: datetime | str | None = None,
    actual_outcome: str = "pending",
    customer_name: str = "",
    customer_phone: str = "",
    previous_order_count: int = 0,
    previous_rto_count: int = 0,
) -> dict[str, Any]:
    """Build a validated document for the 'orders' collection."""
    clean_order_id = _require_non_empty_str(order_id, "order_id")
    clean_seller_id = _require_non_empty_str(seller_id, "seller_id")
    clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
    clean_category = _require_non_empty_str(product_category, "product_category")

    if isinstance(order_value, bool) or not isinstance(order_value, (int, float)) or order_value <= 0:
        raise ValidationError("'order_value' must be a positive number.")

    payment = _require_non_empty_str(payment_mode, "payment_mode")
    payment_normalized = "COD" if payment.upper() == "COD" else payment.capitalize()
    if payment_normalized not in VALID_PAYMENT_MODES:
        raise ValidationError(f"'payment_mode' must be one of {sorted(VALID_PAYMENT_MODES)}.")

    pincode = str(delivery_pincode).strip()
    if not PINCODE_RE.match(pincode):
        raise ValidationError("'delivery_pincode' must be a valid 6-digit Indian pincode.")

    outcome = _require_non_empty_str(actual_outcome, "actual_outcome").lower()
    if outcome not in VALID_ORDER_OUTCOMES:
        raise ValidationError(f"'actual_outcome' must be one of {sorted(VALID_ORDER_OUTCOMES)}.")

    prev_orders = _require_non_negative_int(previous_order_count, "previous_order_count")
    prev_rtos = _require_non_negative_int(previous_rto_count, "previous_rto_count")
    if prev_rtos > prev_orders:
        raise ValidationError("'previous_rto_count' cannot exceed 'previous_order_count'.")

    now = utc_now()
    return {
        "order_id": clean_order_id,
        "seller_id": clean_seller_id,
        "customer_id": clean_customer_id,
        "customer_name": str(customer_name or "").strip(),
        "customer_phone": str(customer_phone or "").strip(),
        "order_value": round(float(order_value), 2),
        "payment_mode": payment_normalized,
        "product_category": clean_category,
        "delivery_pincode": pincode,
        "order_timestamp": _require_datetime(order_timestamp, "order_timestamp"),
        "previous_order_count": prev_orders,
        "previous_rto_count": prev_rtos,
        "actual_outcome": outcome,
        "created_at": now,
        "updated_at": now,
    }


def compute_customer_trust_features(
    order_count: int,
    delivered_count: int,
    rto_count: int,
) -> dict[str, float]:
    """Compute derived historical trust features for a customer profile."""
    order_count = _require_non_negative_int(order_count, "order_count")
    delivered_count = _require_non_negative_int(delivered_count, "delivered_count")
    rto_count = _require_non_negative_int(rto_count, "rto_count")

    if delivered_count + rto_count > order_count:
        raise ValidationError("'delivered_count' + 'rto_count' cannot exceed 'order_count'.")

    completed = delivered_count + rto_count
    if completed == 0:
        return {
            "rto_rate": 0.0,
            "delivery_success_rate": 0.0,
            "trust_score": 50.0,  # Neutral baseline for new customers
        }

    rto_rate = round(rto_count / completed, 4)
    delivery_success_rate = round(delivered_count / completed, 4)
    # Weighted trust score in [0, 100] scaled smoothly with completed order history
    confidence = min(1.0, completed / 5.0)
    trust_score = round(50.0 + (delivery_success_rate - rto_rate) * 50.0 * confidence, 2)

    return {
        "rto_rate": rto_rate,
        "delivery_success_rate": delivery_success_rate,
        "trust_score": max(0.0, min(100.0, trust_score)),
    }


def build_customer_doc(
    *,
    seller_id: str,
    customer_id: str,
    order_count: int = 0,
    delivered_count: int = 0,
    rto_count: int = 0,
) -> dict[str, Any]:
    """Build a validated document for the 'customers' collection."""
    clean_seller_id = _require_non_empty_str(seller_id, "seller_id")
    clean_customer_id = _require_non_empty_str(customer_id, "customer_id")
    trust = compute_customer_trust_features(order_count, delivered_count, rto_count)
    now = utc_now()
    return {
        "seller_id": clean_seller_id,
        "customer_id": clean_customer_id,
        "order_count": order_count,
        "delivered_count": delivered_count,
        "rto_count": rto_count,
        **trust,
        "updated_at": now,
    }


def build_prediction_doc(
    *,
    order_id: str,
    seller_id: str,
    rto_probability: float | int,
    risk_category: str,
    model_version: str,
    prediction_timestamp: datetime | str | None = None,
) -> dict[str, Any]:
    """Build a validated document for the 'predictions' collection."""
    clean_order_id = _require_non_empty_str(order_id, "order_id")
    clean_seller_id = _require_non_empty_str(seller_id, "seller_id")
    clean_version = _require_non_empty_str(model_version, "model_version")

    if isinstance(rto_probability, bool) or not isinstance(rto_probability, (int, float)):
        raise ValidationError("'rto_probability' must be a number between 0 and 1.")
    prob = float(rto_probability)
    if prob < 0.0 or prob > 1.0:
        raise ValidationError("'rto_probability' must be between 0.0 and 1.0.")

    risk = _require_non_empty_str(risk_category, "risk_category").lower()
    if risk not in VALID_RISK_CATEGORIES:
        raise ValidationError(f"'risk_category' must be one of {sorted(VALID_RISK_CATEGORIES)}.")

    return {
        "order_id": clean_order_id,
        "seller_id": clean_seller_id,
        "rto_probability": round(prob, 4),
        "risk_category": risk,
        "model_version": clean_version,
        "prediction_timestamp": _require_datetime(prediction_timestamp, "prediction_timestamp"),
    }


def build_intervention_doc(
    *,
    order_id: str,
    seller_id: str,
    suggested_action: str,
    action_status: str = "pending",
    confirmation_status: str = "unconfirmed",
    intervention_timestamp: datetime | str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Build a validated document for the 'interventions' collection."""
    clean_order_id = _require_non_empty_str(order_id, "order_id")
    clean_seller_id = _require_non_empty_str(seller_id, "seller_id")
    clean_action = _require_non_empty_str(suggested_action, "suggested_action")

    a_status = _require_non_empty_str(action_status, "action_status").lower()
    if a_status not in VALID_ACTION_STATUSES:
        raise ValidationError(f"'action_status' must be one of {sorted(VALID_ACTION_STATUSES)}.")

    c_status = _require_non_empty_str(confirmation_status, "confirmation_status").lower()
    if c_status not in VALID_CONFIRMATION_STATUSES:
        raise ValidationError(
            f"'confirmation_status' must be one of {sorted(VALID_CONFIRMATION_STATUSES)}."
        )

    doc: dict[str, Any] = {
        "order_id": clean_order_id,
        "seller_id": clean_seller_id,
        "suggested_action": clean_action,
        "action_status": a_status,
        "confirmation_status": c_status,
        "intervention_timestamp": _require_datetime(
            intervention_timestamp, "intervention_timestamp"
        ),
        "updated_at": utc_now(),
    }
    if notes:
        doc["notes"] = str(notes).strip()
    return doc


def build_model_metrics_doc(
    *,
    model_version: str,
    evaluation_metrics: dict[str, Any],
    dataset_info: dict[str, Any],
    training_date: datetime | str | None = None,
) -> dict[str, Any]:
    """Build a validated document for the 'model_metrics' collection."""
    clean_version = _require_non_empty_str(model_version, "model_version")
    if not isinstance(evaluation_metrics, dict) or not evaluation_metrics:
        raise ValidationError("'evaluation_metrics' must be a non-empty dictionary.")
    if not isinstance(dataset_info, dict) or not dataset_info:
        raise ValidationError("'dataset_info' must be a non-empty dictionary.")

    return {
        "model_version": clean_version,
        "training_date": _require_datetime(training_date, "training_date"),
        "evaluation_metrics": dict(evaluation_metrics),
        "dataset_info": dict(dataset_info),
        "created_at": utc_now(),
    }
