"""Reusable, seller-isolated MongoDB data access layer (repository pattern).

All Flask routes should interact with MongoDB through these repositories
rather than issuing raw collection queries directly.
"""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from backend.database.connection import get_db
from backend.database.errors import (
    DuplicateOrderError,
    DuplicateRecordError,
    DuplicateUserError,
    ValidationError,
)
from backend.database.validators import (
    VALID_ACTION_STATUSES,
    VALID_CONFIRMATION_STATUSES,
    VALID_ORDER_OUTCOMES,
    build_customer_doc,
    build_intervention_doc,
    build_model_metrics_doc,
    build_order_doc,
    build_prediction_doc,
    build_user_doc,
    utc_now,
)


def _require_seller_id(seller_id: str) -> str:
    if not isinstance(seller_id, str) or not seller_id.strip():
        raise ValidationError("'seller_id' is required for tenant-isolated access.")
    return seller_id.strip()


class BaseRepository:
    """Base repository resolving its collection lazily from the active Flask app."""

    collection_name: str = ""

    def __init__(self, db: Database | None = None) -> None:
        self._db = db

    @property
    def collection(self):
        database = self._db if self._db is not None else get_db()
        return database[self.collection_name]


class UsersRepository(BaseRepository):
    collection_name = "users"

    def create_user(
        self,
        *,
        business_name: str,
        email: str,
        password: str | None = None,
        password_hash: str | None = None,
        role: str = "seller",
        phone: str | None = None,
    ) -> dict[str, Any]:
        doc = build_user_doc(
            business_name=business_name,
            email=email,
            password=password,
            password_hash=password_hash,
            role=role,
            phone=phone,
        )
        try:
            result = self.collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateUserError("A user account with this email already exists.") from exc

        doc["_id"] = result.inserted_id
        # Never return password_hash from create helper
        safe_doc = {k: v for k, v in doc.items() if k != "password_hash"}
        return safe_doc

    def get_by_email(self, email: str, *, include_password_hash: bool = False) -> dict[str, Any] | None:
        clean_email = (email or "").strip().lower()
        if not clean_email:
            return None
        projection = None if include_password_hash else {"password_hash": 0}
        return self.collection.find_one({"email": clean_email}, projection)

    def get_by_id(self, user_id: str) -> dict[str, Any] | None:
        try:
            oid = ObjectId(user_id)
        except (InvalidId, TypeError):
            return None
        return self.collection.find_one({"_id": oid}, {"password_hash": 0})


class OrdersRepository(BaseRepository):
    collection_name = "orders"

    def create_order(self, **order_fields: Any) -> dict[str, Any]:
        doc = build_order_doc(**order_fields)
        try:
            result = self.collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateOrderError(
                f"Order '{doc['order_id']}' already exists for this seller."
            ) from exc
        doc["_id"] = result.inserted_id
        return doc

    def get_order(self, seller_id: str, order_id: str) -> dict[str, Any] | None:
        sid = _require_seller_id(seller_id)
        return self.collection.find_one({"seller_id": sid, "order_id": order_id.strip()})

    def list_orders(
        self,
        seller_id: str,
        *,
        payment_mode: str | None = None,
        actual_outcome: str | None = None,
        delivery_pincode: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        sid = _require_seller_id(seller_id)
        query: dict[str, Any] = {"seller_id": sid}
        if payment_mode:
            query["payment_mode"] = payment_mode
        if actual_outcome:
            query["actual_outcome"] = actual_outcome.lower()
        if delivery_pincode:
            query["delivery_pincode"] = str(delivery_pincode).strip()

        safe_limit = max(1, min(int(limit), 500))
        return list(
            self.collection.find(query)
            .sort("order_timestamp", DESCENDING)
            .limit(safe_limit)
        )

    def update_outcome(self, seller_id: str, order_id: str, actual_outcome: str) -> bool:
        sid = _require_seller_id(seller_id)
        outcome = (actual_outcome or "").strip().lower()
        if outcome not in VALID_ORDER_OUTCOMES:
            raise ValidationError(f"'actual_outcome' must be one of {sorted(VALID_ORDER_OUTCOMES)}.")

        result = self.collection.update_one(
            {"seller_id": sid, "order_id": order_id.strip()},
            {"$set": {"actual_outcome": outcome, "updated_at": utc_now()}},
        )
        return result.matched_count == 1


class CustomersRepository(BaseRepository):
    collection_name = "customers"

    def upsert_customer(
        self,
        *,
        seller_id: str,
        customer_id: str,
        order_count: int = 0,
        delivered_count: int = 0,
        rto_count: int = 0,
    ) -> dict[str, Any]:
        doc = build_customer_doc(
            seller_id=seller_id,
            customer_id=customer_id,
            order_count=order_count,
            delivered_count=delivered_count,
            rto_count=rto_count,
        )
        self.collection.update_one(
            {"seller_id": doc["seller_id"], "customer_id": doc["customer_id"]},
            {"$set": doc},
            upsert=True,
        )
        return doc

    def get_customer(self, seller_id: str, customer_id: str) -> dict[str, Any] | None:
        sid = _require_seller_id(seller_id)
        return self.collection.find_one({"seller_id": sid, "customer_id": customer_id.strip()})


class PredictionsRepository(BaseRepository):
    collection_name = "predictions"

    def create_prediction(self, **prediction_fields: Any) -> dict[str, Any]:
        doc = build_prediction_doc(**prediction_fields)
        result = self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    def get_latest_for_order(self, seller_id: str, order_id: str) -> dict[str, Any] | None:
        sid = _require_seller_id(seller_id)
        return self.collection.find_one(
            {"seller_id": sid, "order_id": order_id.strip()},
            sort=[("prediction_timestamp", DESCENDING)],
        )

    def list_predictions(
        self,
        seller_id: str,
        *,
        risk_category: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        sid = _require_seller_id(seller_id)
        query: dict[str, Any] = {"seller_id": sid}
        if risk_category:
            query["risk_category"] = risk_category.strip().lower()
        safe_limit = max(1, min(int(limit), 500))
        return list(
            self.collection.find(query)
            .sort("prediction_timestamp", DESCENDING)
            .limit(safe_limit)
        )


class InterventionsRepository(BaseRepository):
    collection_name = "interventions"

    def create_intervention(self, **intervention_fields: Any) -> dict[str, Any]:
        doc = build_intervention_doc(**intervention_fields)
        result = self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    def list_interventions(
        self,
        seller_id: str,
        *,
        action_status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        sid = _require_seller_id(seller_id)
        query: dict[str, Any] = {"seller_id": sid}
        if action_status:
            query["action_status"] = action_status.strip().lower()
        safe_limit = max(1, min(int(limit), 500))
        return list(
            self.collection.find(query)
            .sort("intervention_timestamp", DESCENDING)
            .limit(safe_limit)
        )

    def update_status(
        self,
        seller_id: str,
        order_id: str,
        *,
        action_status: str | None = None,
        confirmation_status: str | None = None,
    ) -> bool:
        sid = _require_seller_id(seller_id)
        updates: dict[str, Any] = {"updated_at": utc_now()}

        if action_status is not None:
            a_status = action_status.strip().lower()
            if a_status not in VALID_ACTION_STATUSES:
                raise ValidationError(f"'action_status' must be one of {sorted(VALID_ACTION_STATUSES)}.")
            updates["action_status"] = a_status

        if confirmation_status is not None:
            c_status = confirmation_status.strip().lower()
            if c_status not in VALID_CONFIRMATION_STATUSES:
                raise ValidationError(
                    f"'confirmation_status' must be one of {sorted(VALID_CONFIRMATION_STATUSES)}."
                )
            updates["confirmation_status"] = c_status

        result = self.collection.update_one(
            {"seller_id": sid, "order_id": order_id.strip()},
            {"$set": updates},
        )
        return result.matched_count == 1


class ModelMetricsRepository(BaseRepository):
    collection_name = "model_metrics"

    def record_metrics(self, **metric_fields: Any) -> dict[str, Any]:
        doc = build_model_metrics_doc(**metric_fields)
        try:
            result = self.collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateRecordError(
                f"Metrics for model_version '{doc['model_version']}' already exist."
            ) from exc
        doc["_id"] = result.inserted_id
        return doc

    def get_by_version(self, model_version: str) -> dict[str, Any] | None:
        return self.collection.find_one({"model_version": model_version.strip()})

    def get_latest(self) -> dict[str, Any] | None:
        return self.collection.find_one(sort=[("training_date", DESCENDING)])
