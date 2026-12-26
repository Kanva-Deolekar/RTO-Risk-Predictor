"""Comprehensive tests for seller-isolated order management and CSV upload APIs."""

from __future__ import annotations

import io
import re
from unittest.mock import patch

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from backend import create_app


class FakeInsertResult:
    def __init__(self, inserted_id):
        self.inserted_id = inserted_id


class FakeUpdateResult:
    def __init__(self, matched_count):
        self.matched_count = matched_count


class FakeCursor(list):
    def sort(self, field, direction=-1):
        list.sort(self, key=lambda d: str(d.get(field) or ""), reverse=(direction == -1))
        return self

    def limit(self, n):
        return FakeCursor(self[:n])


class FakeCollection:
    def __init__(self, unique_keys: tuple[tuple[str, ...], ...] = ()):
        self.docs: list[dict] = []
        self.unique_keys = unique_keys

    def _matches(self, doc: dict, query: dict) -> bool:
        for k, v in query.items():
            if k == "$or":
                if not any(self._matches(doc, sub) for sub in v):
                    return False
            elif isinstance(v, dict) and "$regex" in v:
                flags = re.IGNORECASE if "i" in v.get("$options", "") else 0
                if not re.search(v["$regex"], str(doc.get(k, "")), flags):
                    return False
            elif doc.get(k) != v:
                return False
        return True

    def _project(self, doc: dict, projection: dict | None):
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
        stored.setdefault("_id", ObjectId())
        self.docs.append(stored)
        return FakeInsertResult(stored["_id"])

    def find_one(self, query: dict, projection: dict | None = None, sort=None):
        matches = [d for d in self.docs if self._matches(d, query)]
        if not matches:
            return None
        return self._project(matches[0], projection)

    def find(self, query: dict):
        return FakeCursor([dict(d) for d in self.docs if self._matches(d, query)])

    def update_one(self, query: dict, update: dict, upsert: bool = False):
        for doc in self.docs:
            if self._matches(doc, query):
                doc.update(update.get("$set", {}))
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


@pytest.fixture()
def orders_env():
    fake_db = FakeDB()
    app = create_app("testing")
    with patch("backend.database.repositories.get_db", return_value=fake_db):
        with app.test_client() as client:
            yield client, fake_db


def _register_and_login(client, business_name: str, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": business_name,
            "email": email,
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert resp.status_code == 201
    return resp.get_json()["data"]["seller"]["seller_id"]


def test_manual_order_crud_search_filter_and_isolation(orders_env):
    client, _ = orders_env
    seller_a_id = _register_and_login(client, "Seller A", "a@orders.in")

    # Create order (attempting to spoof seller_id must be ignored)
    r1 = client.post(
        "/api/v1/orders",
        json={
            "order_id": "ORD-101",
            "seller_id": "spoofed-seller-id",
            "customer_id": "CUST-1",
            "customer_name": "Rohan Verma",
            "customer_phone": "9876543210",
            "delivery_pincode": "226001",
            "order_value": 2499,
            "payment_mode": "COD",
            "product_category": "Apparel",
            "previous_order_count": 3,
            "previous_rto_count": 1,
            "actual_outcome": "pending",
        },
    )
    assert r1.status_code == 201
    order1 = r1.get_json()["data"]["order"]
    assert order1["seller_id"] == seller_a_id

    # Duplicate order_id for same seller -> 409
    dup = client.post(
        "/api/v1/orders",
        json={
            "order_id": "ORD-101",
            "customer_id": "CUST-1",
            "delivery_pincode": "226001",
            "order_value": 1000,
            "payment_mode": "COD",
            "product_category": "Apparel",
        },
    )
    assert dup.status_code == 409

    # Second order for filtering
    r2 = client.post(
        "/api/v1/orders",
        json={
            "order_id": "ORD-102",
            "customer_id": "CUST-2",
            "customer_name": "Priya Nair",
            "customer_phone": "9123456780",
            "delivery_pincode": "560038",
            "order_value": 1299,
            "payment_mode": "Prepaid",
            "product_category": "Beauty",
            "actual_outcome": "delivered",
        },
    )
    assert r2.status_code == 201

    # Retrieve single order
    detail = client.get("/api/v1/orders/ORD-101")
    assert detail.status_code == 200
    assert detail.get_json()["data"]["order"]["customer_name"] == "Rohan Verma"

    # Search by customer name
    search_resp = client.get("/api/v1/orders?q=rohan")
    assert search_resp.status_code == 200
    assert search_resp.get_json()["data"]["count"] == 1
    assert search_resp.get_json()["data"]["orders"][0]["order_id"] == "ORD-101"

    # Filter by payment_mode, status, pincode
    assert client.get("/api/v1/orders?payment_mode=Prepaid").get_json()["data"]["count"] == 1
    assert client.get("/api/v1/orders?status=delivered").get_json()["data"]["count"] == 1
    assert client.get("/api/v1/orders?pincode=226001").get_json()["data"]["count"] == 1

    # Edit immutable field blocked
    assert client.put("/api/v1/orders/ORD-101", json={"seller_id": "other"}).status_code == 400

    # Edit permitted fields succeeds
    edit = client.put(
        "/api/v1/orders/ORD-101",
        json={"actual_outcome": "rto", "order_value": 2599},
    )
    assert edit.status_code == 200
    updated = edit.get_json()["data"]["order"]
    assert updated["actual_outcome"] == "rto"
    assert updated["order_value"] == 2599.0

    # Seller B cannot access or edit Seller A's orders
    client.post("/api/v1/auth/logout")
    _register_and_login(client, "Seller B", "b@orders.in")
    assert client.get("/api/v1/orders").get_json()["data"]["count"] == 0
    assert client.get("/api/v1/orders/ORD-101").status_code == 404
    assert client.put("/api/v1/orders/ORD-101", json={"actual_outcome": "delivered"}).status_code == 404


def test_csv_upload_validation_duplicates_and_auth(orders_env):
    client, _ = orders_env

    csv_header = (
        "order_id,customer_id,customer_name,customer_phone,delivery_pincode,"
        "order_value,payment_mode,product_category,order_timestamp,"
        "previous_order_count,previous_rto_count,actual_outcome\n"
    )
    csv_payload = (
        csv_header
        + "CSV-1,C1,Aarav,9876543210,400053,1500,COD,Apparel,2026-12-01T10:00:00Z,2,0,delivered\n"
        + "CSV-2,C2,Meera,9876543211,560038,999,Prepaid,Beauty,2026-12-02T11:00:00Z,1,0,pending\n"
        + "CSV-1,C1,Aarav Dup,9876543210,400053,1500,COD,Apparel,2026-12-01T10:00:00Z,2,0,delivered\n"
        + "CSV-BAD-PIN,C3,Invalid Pin,9876543212,00123,800,COD,Apparel,2026-12-03T12:00:00Z,0,0,pending\n"
        + "CSV-BAD-AMT,C4,Invalid Amt,9876543213,110001,-50,COD,Apparel,2026-12-03T12:00:00Z,0,0,pending\n"
    )

    # Unauthorized upload blocked with 401
    unauth = client.post(
        "/api/v1/orders/upload-csv",
        data={"file": (io.BytesIO(csv_payload.encode("utf-8")), "orders.csv")},
        content_type="multipart/form-data",
    )
    assert unauth.status_code == 401

    # Authenticate
    _register_and_login(client, "CSV Seller", "csv@orders.in")

    # Missing required columns rejected with 400
    bad_cols = client.post(
        "/api/v1/orders/upload-csv",
        data={"file": (io.BytesIO(b"order_id,amount\nX1,100\n"), "bad.csv")},
        content_type="multipart/form-data",
    )
    assert bad_cols.status_code == 400

    # Valid upload saves good rows and reports duplicates + invalid rows separately
    resp = client.post(
        "/api/v1/orders/upload-csv",
        data={"file": (io.BytesIO(csv_payload.encode("utf-8")), "history.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    summary = resp.get_json()["data"]
    assert summary["total_rows"] == 5
    assert summary["success_count"] == 2
    assert summary["duplicate_count"] == 1
    assert summary["failed_count"] == 3
    assert len(summary["invalid_rows"]) == 3

    # Verify saved rows exist in DB
    listed = client.get("/api/v1/orders").get_json()["data"]
    assert listed["count"] == 2
