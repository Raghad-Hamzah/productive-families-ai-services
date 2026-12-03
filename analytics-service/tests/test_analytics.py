"""Analytics service tests."""

import pytest

from app import create_app


@pytest.fixture()
def client():
    """Create a Flask test client."""
    app = create_app()
    app.config.update(TESTING=True)

    with app.test_client() as test_client:
        yield test_client


def base_metrics():
    """Return valid backend metrics."""
    return {
        "active_products": 12,
        "total_orders": 40,
        "completed_orders": 32,
        "rejected_orders": 0,
        "total_order_value_yer": "0.00",
        "top_products": [],
        "active_offers": 2,
        "low_demand_products": [],
        "participating_campaigns": 1,
    }


def test_health_returns_deterministic_engine(client):
    """Health must report the deterministic analytics engine."""
    response = client.get("/api/v1/analytics/health")

    assert response.status_code == 200

    data = response.get_json()

    assert data["healthy"] is True
    assert data["summary_engine"] == "deterministic-rules"
    assert data["llm_model"] is None


def test_invalid_metrics_are_rejected(client):
    """Invalid store metrics must return HTTP 400."""
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 0, "metrics": {}},
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_metrics"


def test_rejected_orders_create_high_priority_recommendation(client):
    """Rejected orders must produce a high-priority recommendation."""
    metrics = base_metrics()
    metrics["rejected_orders"] = 3

    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 501, "metrics": metrics},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["store_id"] == 501
    assert len(data["recommendations"]) == 1
    assert data["recommendations"][0]["priority"] == "high"
    assert data["recommendations"][0]["based_on_metrics"] == [
        "rejected_orders"
    ]
    assert data["based_on_metrics"]["rejected_orders"] == 3


def test_low_demand_and_zero_products_create_two_recommendations(client):
    """Two backend conditions must produce two recommendations."""
    metrics = base_metrics()
    metrics["active_products"] = 0
    metrics["low_demand_products"] = [
        {
            "product_id": 2002,
            "product_name": "Test product",
            "orders_count": 1,
        }
    ]

    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 502, "metrics": metrics},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert len(data["recommendations"]) == 2

    priorities = {
        item["based_on_metrics"][0]: item["priority"]
        for item in data["recommendations"]
    }

    assert priorities["low_demand_products"] == "medium"
    assert priorities["active_products"] == "high"


def test_clean_metrics_create_default_recommendation(client):
    """No warning metrics must produce the default recommendation."""
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 503, "metrics": base_metrics()},
    )

    assert response.status_code == 200

    data = response.get_json()

    assert len(data["recommendations"]) == 1
    assert data["recommendations"][0]["priority"] == "low"
    assert data["recommendations"][0]["based_on_metrics"] == [
        "active_products",
        "total_orders",
        "completed_orders",
    ]
    assert data["based_on_metrics"]["active_products"] == 12
    assert data["based_on_metrics"]["total_orders"] == 40
