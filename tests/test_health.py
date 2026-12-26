"""Smoke tests for Flask API health and all frontend UI pages."""

import pytest
from backend import create_app


@pytest.fixture()
def client():
    app = create_app("testing")
    with app.test_client() as test_client:
        yield test_client


def test_health_endpoint(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    body = response.get_json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert "database" in body["data"]["modules"]
    assert "database_name" in body["data"]["modules"]
    assert body["data"]["modules"]["ml_model"] == "not_loaded"
    assert body["data"]["modules"]["whatsapp_api"] == "not_configured"


@pytest.mark.parametrize(
    "path, expected_text",
    [
        ("/", b"Predict Return To Origin Risk"),
        ("/register", b"Create Seller Account"),
        ("/login", b"Welcome Back"),
        ("/dashboard", b"Total Orders"),
        ("/orders", b"Upload CSV"),
        ("/predict", b"Predict RTO Risk"),
        ("/analytics", b"Pincode-Level RTO Heatmap"),
        ("/interventions", b"Manual Review"),
        ("/settings", b"Seller Profile"),
    ],
)
def test_frontend_pages_render(client, path, expected_text):
    response = client.get(path)
    assert response.status_code == 200, f"{path} returned {response.status_code}"
    assert expected_text in response.data
