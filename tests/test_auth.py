"""Tests for seller authentication, session protection, profile API, and tenant isolation."""

from __future__ import annotations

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
        list.sort(self, key=lambda d: d.get(field), reverse=(direction == -1))
        return self

    def limit(self, n):
        return FakeCursor(self[:n])


class FakeCollection:
    def __init__(self, unique_keys: tuple[tuple[str, ...], ...] = ()):
        self.docs: list[dict] = []
        self.unique_keys = unique_keys

    def _matches(self, doc: dict, query: dict) -> bool:
        return all(doc.get(k) == v for k, v in query.items())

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
def auth_client():
    fake_db = FakeDB()
    app = create_app("testing")
    with patch("backend.database.repositories.get_db", return_value=fake_db):
        with app.test_client() as client:
            yield client, fake_db


def test_register_login_logout_flow(auth_client):
    client, fake_db = auth_client

    # 1. Register seller
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Alpha D2C",
            "email": "Alpha@Brand.in",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.get_json()
    assert reg_body["success"] is True
    assert reg_body["data"]["seller"]["email"] == "alpha@brand.in"
    assert "password" not in reg_body["data"]["seller"]
    assert "password_hash" not in reg_body["data"]["seller"]

    # Password stored in DB must be hashed, never plain-text
    stored_doc = fake_db.users.docs[0]
    assert stored_doc["password_hash"] != "Password@123"

    # 2. Duplicate email rejected with 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Duplicate Brand",
            "email": "alpha@brand.in",
            "password": "AnotherPassword123",
            "confirm_password": "AnotherPassword123",
        },
    )
    assert dup.status_code == 409

    # 3. Authenticated session works on /auth/me and /dashboard
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.get_json()["data"]["seller"]["email"] == "alpha@brand.in"
    assert client.get("/dashboard").status_code == 200

    # 4. Logout clears session
    out = client.post("/api/v1/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/dashboard").status_code == 302

    # 5. Invalid login rejected with 401 (generic message)
    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "alpha@brand.in", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.get_json()["message"] == "Invalid email or password."

    bad_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@brand.in", "password": "Password@123"},
    )
    assert bad_email.status_code == 401
    assert bad_email.get_json()["message"] == "Invalid email or password."

    # 6. Valid login succeeds
    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alpha@brand.in", "password": "Password@123"},
    )
    assert good_login.status_code == 200
    assert good_login.get_json()["data"]["seller"]["business_name"] == "Alpha D2C"


def test_registration_validation_errors(auth_client):
    client, _ = auth_client

    mismatch = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Valid Biz",
            "email": "valid@brand.in",
            "password": "Password@123",
            "confirm_password": "DifferentPassword",
        },
    )
    assert mismatch.status_code == 400

    weak = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Valid Biz",
            "email": "valid@brand.in",
            "password": "short",
            "confirm_password": "short",
        },
    )
    assert weak.status_code == 400


def test_protected_routes_and_profile_update(auth_client):
    client, _ = auth_client

    # Unauthenticated API calls return 401
    assert client.get("/api/v1/profile").status_code == 401
    assert client.get("/api/v1/dashboard/summary").status_code == 401

    # Unauthenticated dashboard pages redirect to /login
    for path in ("/dashboard", "/orders", "/predict", "/analytics", "/interventions", "/settings"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    # Register & update profile
    client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Beta Brand",
            "email": "beta@brand.in",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )

    # Blocked restricted field rejected
    blocked = client.put("/api/v1/profile", json={"role": "admin"})
    assert blocked.status_code == 400

    # Allowed fields update cleanly
    updated = client.put(
        "/api/v1/profile",
        json={"business_name": "Beta D2C Labs", "dispatch_city": "Pune"},
    )
    assert updated.status_code == 200
    profile = updated.get_json()["data"]["profile"]
    assert profile["business_name"] == "Beta D2C Labs"
    assert profile["dispatch_city"] == "Pune"
    assert "password_hash" not in profile


def test_dashboard_summary_is_seller_isolated(auth_client):
    client, fake_db = auth_client

    # Seller A registers
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Seller A",
            "email": "a@brand.in",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    seller_a_id = reg_a.get_json()["data"]["seller"]["seller_id"]

    # Seed an order owned by Seller A only
    fake_db.orders.insert_one(
        {
            "order_id": "ORD-A1",
            "seller_id": seller_a_id,
            "order_value": 1500.0,
            "actual_outcome": "rto",
        }
    )

    summary_a = client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert summary_a["total_orders"] == 1
    assert summary_a["rto_orders"] == 1
    assert summary_a["rto_rate"] == 100.0

    # Logout and register Seller B -> must see 0 orders
    client.post("/api/v1/auth/logout")
    client.post(
        "/api/v1/auth/register",
        json={
            "business_name": "Seller B",
            "email": "b@brand.in",
            "password": "Password@123",
            "confirm_password": "Password@123",
        },
    )
    summary_b = client.get("/api/v1/dashboard/summary").get_json()["data"]
    assert summary_b["total_orders"] == 0
    assert summary_b["rto_orders"] == 0
    assert summary_b["total_order_value"] == 0.0
