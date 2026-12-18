import pytest

from app import create_app


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def test_internal_token_is_optional_when_unset(client, monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 10, "metrics": {}},
    )
    assert response.status_code == 200


def test_internal_token_rejects_missing_or_wrong_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    payload = {"store_id": 10, "metrics": {}}

    for headers in ({}, {"X-Internal-Service-Key": "wrong-secret"}):
        response = client.post(
            "/api/v1/analytics/merchant-insights",
            json=payload,
            headers=headers,
        )
        assert response.status_code == 401
        assert response.get_json() == {
            "code": "unauthorized",
            "message": "valid internal service key is required",
            "details": [],
        }


def test_internal_token_accepts_matching_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 10, "metrics": {}},
        headers={"X-Internal-Service-Key": "expected-secret"},
    )
    assert response.status_code == 200


def test_health_does_not_require_internal_token(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    response = client.get("/api/v1/analytics/health")
    assert response.status_code == 200
