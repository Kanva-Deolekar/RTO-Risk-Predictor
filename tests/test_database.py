"""Unit tests for MongoDB validators, repositories, seller isolation, and DB health API."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from pymongo.errors import DuplicateKeyError

from backend import create_app
from backend.database.errors import (
    DuplicateOrderError,
    DuplicateUserError,
    ValidationError,
)
from backend.database.repositories import (
    CustomersRepository,
    InterventionsRepository,
    OrdersRepository,
    UsersRepository,
)
from backend.database.validators import (
    build_order_doc,
    build_prediction_doc,
    compute_customer_trust_features,
    verify_password,
)


class FakeInsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class FakeUpdateResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count


class FakeCursor(list):
    def sort(self, field, direction=-1):
        list.sort(self, key=lambda d: d.get(field), reverse=(direction == -1))
        return self

    def limit(self, n):
        return FakeCursor(self[:n])


class FakeCollection:
    """Minimal in-memory PyMongo collection double for unit tests."""

    def __init__(self, unique_keys: tuple[tuple[str, ...], ...] = ()):
        self.docs: list[dict] = []
        self.unique_keys = unique_keys
        self._next_id = 1

    def _matches(self, doc: dict, query: dict) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

    def _apply_projection(self, doc: dict, projection: dict | None):
        if projection is None:
            return dict(doc)
        excluded = {k for k, v in projection.items() if not v}
        return {k: v for k, v in doc.items() if k not in excluded}

    def insert_one(self, doc: dict):
        for key_tuple in self.unique_keys:
            for existing in self.docs:
                if all(existing.get(k) == doc.get(k) for k in key_tuple):
                    raise DuplicateKeyError(f"Duplicate key on {key_tuple}")
        stored = dict(doc)
        stored.setdefault("_id", f"fake-{self._next_id}")
        self._next_id += 1
        self.docs.append(stored)
        return FakeInsertResult(stored["_id"])

    def find_one(self, query: dict, projection: dict | None = None, sort=None):
        matches = [d for d in self.docs if self._matches(d, query)]
        if not matches:
            return None
        return self._apply_projection(matches[0], projection)

    def find(self, query: dict):
        return FakeCursor([dict(d) for d in self.docs if self._matches(d, query)])

    def update_one(self, query: dict, update: dict, upsert: bool = False):
        for doc in self.docs:
            if self._matches(doc, query):
                if "$set" in update:
                    doc.update(update["$set"])
                return FakeUpdateResult(1)
        if upsert:
            new_doc = dict(query)
            new_doc.update(update.get("$set", {}))
            self.docs.append(new_doc)
            return FakeUpdateResult(1)
        return FakeUpdateResult(0)


class FakeDB:
    def __init__(self):
        self.users = FakeCollection(unique_keys=(("email",),))
        self.orders = FakeCollection(unique_keys=(("seller_id", "order_id"),))
        self.customers = FakeCollection(unique_keys=(("seller_id", "customer_id"),))
        self.predictions = FakeCollection()
        self.interventions = FakeCollection()
        self.model_metrics = FakeCollection(unique_keys=(("model_version",),))

    def __getitem__(self, name: str):
        return getattr(self, name)


def test_user_password_is_hashed_never_plaintext():
    db = FakeDB()
    repo = UsersRepository(db)

    created = repo.create_user(
        business_name="Test Seller",
        email="Seller@Example.com",
        password="StrongPassword123",
    )
    assert created["email"] == "seller@example.com"
    assert "password" not in created
    assert "password_hash" not in created

    stored = repo.get_by_email("seller@example.com", include_password_hash=True)
    assert stored is not None
    assert stored["password_hash"] != "StrongPassword123"
    assert verify_password(stored["password_hash"], "StrongPassword123") is True
    assert verify_password(stored["password_hash"], "WrongPassword") is False

    with pytest.raises(DuplicateUserError):
        repo.create_user(
            business_name="Duplicate",
            email="seller@example.com",
            password="AnotherPassword123",
        )


def test_order_validation_and_duplicate_handling():
    db = FakeDB()
    repo = OrdersRepository(db)

    repo.create_order(
        order_id="ORD-1001",
        seller_id="seller-A",
        customer_id="cust-1",
        order_value=1499.0,
        payment_mode="cod",
        product_category="Apparel",
        delivery_pincode="400053",
    )

    # Same order_id for same seller -> DuplicateOrderError
    with pytest.raises(DuplicateOrderError):
        repo.create_order(
            order_id="ORD-1001",
            seller_id="seller-A",
            customer_id="cust-1",
            order_value=1499.0,
            payment_mode="COD",
            product_category="Apparel",
            delivery_pincode="400053",
        )

    # Same order_id for a DIFFERENT seller is allowed
    order_b = repo.create_order(
        order_id="ORD-1001",
        seller_id="seller-B",
        customer_id="cust-2",
        order_value=999.0,
        payment_mode="Prepaid",
        product_category="Beauty",
        delivery_pincode="560038",
    )
    assert order_b["seller_id"] == "seller-B"

    # Invalid pincode rejected
    with pytest.raises(ValidationError):
        build_order_doc(
            order_id="ORD-BAD",
            seller_id="seller-A",
            customer_id="cust-1",
            order_value=500,
            payment_mode="COD",
            product_category="Apparel",
            delivery_pincode="00123",
        )


def test_seller_isolation_on_orders_and_interventions():
    db = FakeDB()
    orders_repo = OrdersRepository(db)
    interventions_repo = InterventionsRepository(db)

    orders_repo.create_order(
        order_id="ORD-2001",
        seller_id="seller-A",
        customer_id="cust-1",
        order_value=2100,
        payment_mode="COD",
        product_category="Footwear",
        delivery_pincode="226001",
    )
    interventions_repo.create_intervention(
        order_id="ORD-2001",
        seller_id="seller-A",
        suggested_action="Send WhatsApp COD confirmation",
    )

    # Seller B cannot read or update Seller A's order or intervention
    assert orders_repo.get_order("seller-B", "ORD-2001") is None
    assert orders_repo.update_outcome("seller-B", "ORD-2001", "delivered") is False
    assert interventions_repo.list_interventions("seller-B") == []
    assert (
        interventions_repo.update_status("seller-B", "ORD-2001", action_status="approved")
        is False
    )

    # Seller A can access and update their own record
    assert orders_repo.get_order("seller-A", "ORD-2001") is not None
    assert orders_repo.update_outcome("seller-A", "ORD-2001", "delivered") is True


def test_customer_trust_features_and_prediction_bounds():
    db = FakeDB()
    cust_repo = CustomersRepository(db)

    doc = cust_repo.upsert_customer(
        seller_id="seller-A",
        customer_id="cust-10",
        order_count=5,
        delivered_count=4,
        rto_count=1,
    )
    assert doc["rto_rate"] == 0.2
    assert doc["delivery_success_rate"] == 0.8
    assert doc["trust_score"] == 80.0

    with pytest.raises(ValidationError):
        compute_customer_trust_features(order_count=2, delivered_count=2, rto_count=1)

    with pytest.raises(ValidationError):
        build_prediction_doc(
            order_id="ORD-1",
            seller_id="seller-A",
            rto_probability=1.5,
            risk_category="high",
            model_version="v1.0",
        )


def test_db_health_endpoint_never_leaks_credentials():
    app = create_app("testing")
    secret_uri = "mongodb+srv://super_secret_user:super_secret_pass@cluster.mongodb.net/"
    app.config["MONGODB_URI"] = secret_uri

    mocked_status = {
        "connected": False,
        "status": "unreachable",
        "database": "rto_predictor",
        "error": "Unable to reach MongoDB Atlas cluster.",
    }
    with patch("backend.routes.health.ping_db", return_value=mocked_status):
        client = app.test_client()
        response = client.get("/api/v1/health/db")

    assert response.status_code == 503
    raw = response.get_data(as_text=True)
    assert "super_secret_user" not in raw
    assert "super_secret_pass" not in raw
    assert "mongodb+srv://" not in raw
