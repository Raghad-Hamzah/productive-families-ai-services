"""Coordinator service tests."""

from unittest.mock import Mock

import pytest

from app import create_app
from schemas.coordinator import CoordinatorRequest
from services import coordinator_service as coordinator_module
from services.coordinator_service import CoordinatorService


@pytest.fixture()
def client():
    """Create a Flask test client."""
    app = create_app()
    app.config.update(TESTING=True)

    with app.test_client() as test_client:
        yield test_client


def test_inactive_subscription_uses_fallback_without_calling_gemini(
    monkeypatch,
):
    """Inactive subscriptions must not call Gemini."""
    gemini_mock = Mock()

    monkeypatch.setattr(
        coordinator_module,
        "get_gemini_service",
        lambda: gemini_mock,
    )

    service = CoordinatorService()
    request = CoordinatorRequest(
        message="\u0623\u0631\u064a\u062f \u0647\u062f\u064a\u0629 \u0644\u0632\u0648\u0627\u062c",
        subscription_active=False,
    )

    response = service.respond(request)

    assert response.source == "fallback"
    assert response.needs_clarification is False
    assert "\u0627\u0634\u062a\u0631\u0627\u0643 \u0641\u0639\u0627\u0644" in response.reply
    gemini_mock.respond.assert_not_called()


def test_fallback_extracts_occasion_when_gemini_fails(monkeypatch):
    """Fallback must be used when Gemini fails."""
    gemini_mock = Mock()
    gemini_mock.respond.side_effect = RuntimeError("Gemini unavailable")

    monkeypatch.setattr(
        coordinator_module,
        "get_gemini_service",
        lambda: gemini_mock,
    )

    service = CoordinatorService()
    request = CoordinatorRequest(
        message="\u0623\u0631\u064a\u062f \u0647\u062f\u064a\u0629 \u0645\u0646\u0627\u0633\u0628\u0629 \u0644\u0632\u0648\u0627\u062c",
        subscription_active=True,
    )

    response = service.respond(request)

    assert response.source == "fallback"
    assert response.entities.occasion == "\u0632\u0648\u0627\u062c"
    assert response.needs_clarification is True
    assert response.products == []


def test_successful_gemini_response_is_returned(monkeypatch):
    """A valid Gemini response must be returned."""
    gemini_mock = Mock()
    gemini_mock.respond.return_value = Mock(
        reply="Test response",
        needs_clarification=False,
        clarification_question=None,
        entities={
            "occasion": "\u0632\u0648\u0627\u062c",
            "product_type": "\u0647\u062f\u064a\u0629",
            "budget": 50000,
            "governorate": "\u0635\u0646\u0639\u0627\u0621",
            "district": None,
            "preferences": [],
            "recipient": None,
        },
    )

    monkeypatch.setattr(
        coordinator_module,
        "get_gemini_service",
        lambda: gemini_mock,
    )

    service = CoordinatorService()
    request = CoordinatorRequest(
        message="Test message",
        subscription_active=True,
    )

    response = service.respond(request)

    assert response.source == "llm"
    assert response.reply == "Test response"
    assert response.entities.occasion == "\u0632\u0648\u0627\u062c"
    assert response.entities.governorate == "\u0635\u0646\u0639\u0627\u0621"
    assert response.products == []


def test_respond_route_rejects_invalid_request(client):
    """The route must reject invalid requests."""
    response = client.post(
        "/api/v1/coordinator/respond",
        json={"subscription_active": True},
    )

    assert response.status_code == 400

    data = response.get_json()

    assert data["code"] == "invalid_request"


def test_respond_route_handles_inactive_subscription(client):
    """The route must handle inactive subscriptions safely."""
    response = client.post(
        "/api/v1/coordinator/respond",
        json={
            "message": "Test message",
            "session_id": 1002,
            "subscription_active": False,
        },
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["source"] == "fallback"
    assert data["needs_clarification"] is False
    assert "\u0627\u0634\u062a\u0631\u0627\u0643 \u0641\u0639\u0627\u0644" in data["reply"]
