from unittest.mock import Mock

import pytest

from app import create_app
from routes import coordinator as coordinator_route_module


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def inactive_request():
    return {"message": "hello", "subscription_active": False}


def test_internal_token_is_optional_when_unset(client, monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    response = client.post(
        "/api/v1/coordinator/respond",
        json=inactive_request(),
    )
    assert response.status_code == 200


def test_internal_token_rejects_missing_or_wrong_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    for headers in ({}, {"X-Internal-Service-Key": "wrong-secret"}):
        response = client.post(
            "/api/v1/coordinator/respond",
            json=inactive_request(),
            headers=headers,
        )
        assert response.status_code == 401
        assert response.get_json()["code"] == "unauthorized"


def test_internal_token_accepts_matching_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    response = client.post(
        "/api/v1/coordinator/respond",
        json=inactive_request(),
        headers={"X-Internal-Service-Key": "expected-secret"},
    )
    assert response.status_code == 200


def test_health_does_not_require_internal_token(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    service = Mock()
    service.check_llm.return_value = "test-model"
    monkeypatch.setattr(
        coordinator_route_module,
        "get_coordinator_service",
        lambda: service,
    )
    response = client.get("/api/v1/coordinator/health")
    assert response.status_code == 200


def test_health_error_does_not_disclose_exception(client, monkeypatch):
    service = Mock()
    service.check_llm.side_effect = RuntimeError("private-provider-detail")
    monkeypatch.setattr(
        coordinator_route_module,
        "get_coordinator_service",
        lambda: service,
    )
    response = client.get("/api/v1/coordinator/health")
    assert response.status_code == 503
    assert response.get_json()["reason"] == "service_unavailable"
    assert "private-provider-detail" not in response.get_data(as_text=True)
