"""Tests for the Coordinator v0.4 search-readiness and entity rules."""

import pytest

from schemas.coordinator import CoordinatorRequest
from services import coordinator_service as coordinator_module
from services.coordinator_service import CoordinatorService


class FailingGemini:
    def respond(self, *args, **kwargs):
        raise RuntimeError("Gemini unavailable in this test")


@pytest.fixture()
def fallback_service(monkeypatch):
    monkeypatch.setattr(
        coordinator_module,
        "get_gemini_service",
        lambda: FailingGemini(),
    )
    return CoordinatorService()


def test_ready_when_search_intent_and_product_type_are_clear(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(message="أريد عطرًا")
    )

    assert response.ready_for_search is True
    assert response.entities.product_type == "عطر"
    assert response.entities.occasion is None


def test_occasion_without_product_type_is_not_ready(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(message="أريد هدية لزواج")
    )

    assert response.ready_for_search is False
    assert response.needs_clarification is True
    assert "نوع المنتج" in response.clarification_question


def test_budget_without_explicit_currency_requires_clarification(
    fallback_service,
):
    response = fallback_service.respond(
        CoordinatorRequest(message="أريد عطرًا بميزانية 5000")
    )

    assert response.ready_for_search is False
    assert response.entities.budget == 5000
    assert response.entities.currency is None
    assert response.needs_clarification is True
    assert response.clarification_question == (
        "هل الميزانية بالريال اليمني أم بالريال السعودي؟"
    )


def test_budget_with_explicit_sar_is_ready(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(
            message="أريد عطرًا بميزانية 5000 ريال سعودي"
        )
    )

    assert response.ready_for_search is True
    assert response.entities.currency == "SAR"
    assert response.needs_clarification is False


def test_budget_with_explicit_yer_is_ready(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(
            message="أريد عطرًا بميزانية 5000 ريال يمني"
        )
    )

    assert response.ready_for_search is True
    assert response.entities.currency == "YER"


def test_product_type_without_search_intent_is_not_ready(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(message="العطر جميل")
    )

    assert response.entities.product_type == "عطر"
    assert response.ready_for_search is False


def test_arabic_word_boundaries_prevent_partial_substring_matches(
    fallback_service,
):
    response = fallback_service.respond(
        CoordinatorRequest(message="سعيد يسكن في شارع إبداعي")
    )

    assert response.entities.occasion is None
    assert response.entities.governorate is None


def test_district_extraction_stops_before_budget_clause(fallback_service):
    response = fallback_service.respond(
        CoordinatorRequest(
            message="أريد عطرًا في صنعاء مديرية السبعين بميزانية 5000 ريال سعودي"
        )
    )

    assert response.entities.governorate == "صنعاء"
    assert response.entities.district == "السبعين"
    assert response.entities.budget == 5000
    assert response.entities.currency == "SAR"
    assert response.ready_for_search is True


def test_multi_turn_history_preserves_occasion_intent_and_currency(
    fallback_service,
):
    response = fallback_service.respond(
        CoordinatorRequest(
            message="عطر في صنعاء بميزانية 5000 ريال سعودي",
            history=[
                {"role": "user", "content": "أريد هدية لزواج"},
                {"role": "assistant", "content": "ما نوع المنتج؟"},
            ],
        )
    )

    assert response.entities.occasion == "زواج"
    assert response.entities.product_type == "عطر"
    assert response.entities.governorate == "صنعاء"
    assert response.entities.budget == 5000
    assert response.entities.currency == "SAR"
    assert response.ready_for_search is True
