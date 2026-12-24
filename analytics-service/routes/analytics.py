"""مسارات خدمة التحليلات والتوصيات."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from schemas.analytics import MerchantInsightsRequest, PlatformMetricsRequest
from services.analytics_service import get_analytics_service
from services.gemini_summary import resolve_analytics_llm_credentials


analytics_bp = Blueprint("analytics", __name__)


@analytics_bp.get("/api/v1/analytics/health")
def health_check():
    """فحص جاهزية خدمة التحليلات."""
    creds = resolve_analytics_llm_credentials()
    return jsonify(
        {
            "healthy": True,
            "summary_engine": "deterministic-rules",
            "llm_model": None,
            "llm_ready": creds is not None,
            "active_llm_model": creds[1] if creds is not None else None,
        }
    ), 200


@analytics_bp.post("/api/v1/analytics/merchant-insights")
def merchant_insights():
    """توليد ملخص وتوصيات من مؤشرات Backend."""
    try:
        payload = MerchantInsightsRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_metrics",
                "message": "valid store_id and backend metrics are required",
            }
        ), 400

    response = get_analytics_service().generate_insights(payload)
    return jsonify(response.model_dump(mode="json")), 200


@analytics_bp.post("/api/v1/analytics/platform-insights")
def platform_insights():
    """توليد ملخص وتوصيات إدارية شاملة على مستوى المنصة."""
    try:
        payload = PlatformMetricsRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_metrics",
                "message": "valid platform metrics are required",
            }
        ), 400

    response = get_analytics_service().generate_platform_insights(payload)
    return jsonify(response.model_dump(mode="json")), 200
