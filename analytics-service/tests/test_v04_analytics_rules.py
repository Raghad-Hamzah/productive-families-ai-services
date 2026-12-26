import pytest

from app import create_app


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def payload(metrics=None):
    return {"store_id": 601, "metrics": metrics or {}}


def test_top_products_create_positive_recommendation(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "top_products": [{
                "product_id": 12,
                "product_name": "Top product",
                "orders_count": 8,
            }],
            "active_offers": 1,
            "participating_campaigns": 1,
        }),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert any(item["based_on_metrics"] == ["top_products"] for item in recommendations)


def test_no_active_offers_with_active_products_creates_recommendation(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "active_offers": 0,
            "participating_campaigns": 1,
        }),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert any(
        item["based_on_metrics"] == ["active_products", "active_offers"]
        for item in recommendations
    )


def test_no_campaigns_with_active_products_creates_recommendation(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "active_offers": 1,
            "participating_campaigns": 0,
        }),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert any(
        item["based_on_metrics"] == ["participating_campaigns"]
        for item in recommendations
    )


def test_no_campaigns_recommendation_does_not_require_active_products(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({"active_products": 0, "participating_campaigns": 0}),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert any(
        item["based_on_metrics"] == ["participating_campaigns"]
        for item in recommendations
    )


def test_high_rejection_rate_threshold_triggers_rate_recommendation(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "total_orders": 10,
            "completed_orders": 8,
            "rejected_orders": 2,
            "active_offers": 1,
            "participating_campaigns": 1,
        }),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert len(recommendations) == 1
    assert recommendations[0]["priority"] == "high"
    assert recommendations[0]["based_on_metrics"] == ["rejected_orders", "total_orders"]


def test_rejection_below_threshold_keeps_general_rejected_orders_rule(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "total_orders": 10,
            "completed_orders": 9,
            "rejected_orders": 1,
            "active_offers": 1,
            "participating_campaigns": 1,
        }),
    )
    assert response.status_code == 200
    recommendations = response.get_json()["recommendations"]
    assert len(recommendations) == 1
    assert recommendations[0]["priority"] == "high"
    assert recommendations[0]["based_on_metrics"] == ["rejected_orders"]


def test_summary_keeps_sar_and_yer_values_separate(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "active_products": 3,
            "total_orders": 5,
            "completed_orders": 5,
            "rejected_orders": 0,
            "total_order_value_sar": "450.25",
            "total_order_value_yer": "120000.50",
            "active_offers": 1,
            "participating_campaigns": 1,
        }),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["based_on_metrics"]["total_order_value_sar"] == "450.25"
    assert body["based_on_metrics"]["total_order_value_yer"] == "120000.50"
    assert len(body["summary"].split()) <= 20
    assert "مبيعات" not in body["summary"]


@pytest.mark.parametrize(
    "total,completed,rejected",
    [(0, 0, 1), (0, 1, 0), (10, 8, 3), (10, 11, 0)],
)
def test_contradictory_order_counts_are_rejected(
    client, total, completed, rejected
):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({
            "total_orders": total,
            "completed_orders": completed,
            "rejected_orders": rejected,
        }),
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_metrics"


def test_negative_values_are_rejected(client):
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json=payload({"active_products": -1}),
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_metrics"
