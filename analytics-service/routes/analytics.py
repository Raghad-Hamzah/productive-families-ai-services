"""مسارات خدمة التحليلات والتوصيات."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from schemas.analytics import MerchantInsightsRequest
from services.analytics_service import get_analytics_service


analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.get("/api/v1/analytics/health")
def health_check():
    """فحص جاهزية خدمة التحليلات."""
    return jsonify(
        {
            "healthy": True,
            "summary_engine": "deterministic-rules",
            "llm_model": None,
        }
    ), 200


@analytics_bp.post("/api/v1/analytics/merchant-insights")
def merchant_insights():
    """توليد ملخص وتوصيات من مؤشرات Backend."""
    try:
        payload = MerchantInsightsRequest.model_validate(request.get_json())
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_metrics",
                "message": "valid store_id and backend metrics are required",
            }
        ), 400

    response = get_analytics_service().generate_insights(payload)
    return jsonify(response.model_dump(mode="json")), 200
