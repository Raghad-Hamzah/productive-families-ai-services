"""مسارات خدمة المنسق الذكي."""

from __future__ import annotations

import logging

from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from schemas.coordinator import CoordinatorRequest
from schemas.planner import (
    CoordinatorChatRequest,
    CoordinatorPlanRequest,
    CoordinatorSwapRequest,
)
from services.chat_service import get_chat_service
from services.coordinator_service import get_coordinator_service
from services.planner_service import ENGINE_NAME, get_planner_service


coordinator_bp = Blueprint("coordinator", __name__)
logger = logging.getLogger(__name__)


@coordinator_bp.get("/health")
def root_health_check():
    """نقطة فحص الصحة المختصرة لخدمة المنسق."""
    return jsonify(
        {
            "healthy": True,
            "service": "coordinator-service",
            "engine": ENGINE_NAME,
        }
    ), 200


@coordinator_bp.get("/api/v1/coordinator/health")
def health_check():
    """فحص جاهزية المنسق الذكي ومحرك التخطيط وGemini الاختياري."""
    service = get_coordinator_service()

    try:
        service_name = service.check_llm()
    except Exception as exc:
        logger.error(
            "Coordinator health check failed; error_type=%s",
            type(exc).__name__,
        )
        return jsonify(
            {
                "healthy": False,
                "llm_ready": False,
                "agent_ready": True,
                "reason": "service_unavailable",
            }
        ), 503

    return jsonify(
        {
            "healthy": True,
            "service": "coordinator-service",
            "engine": ENGINE_NAME,
            "llm_ready": service_name is not None,
            "agent_ready": True,
            "provider": "gemini",
            "model": service_name,
        }
    ), 200


@coordinator_bp.post("/api/v1/coordinator/chat")
def chat_and_coordinate():
    """محادثة تفاعلية طبيعية عبر Gemini مع استدعاء التخطيط تلقائيًا عند الجاهزية."""
    try:
        payload = CoordinatorChatRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_request",
                "message": "valid coordinator chat request is required",
                "details": [],
            }
        ), 400

    response = get_chat_service().chat(payload)
    return jsonify(response.model_dump(mode="json")), 200


@coordinator_bp.post("/api/v1/coordinator/plan")
def plan_occasion():
    """تخطيط باقة مناسبة متكاملة من مرشحي Backend دون هلوسة."""
    try:
        payload = CoordinatorPlanRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_request",
                "message": "valid coordinator plan request is required",
                "details": [],
            }
        ), 400

    response = get_planner_service().plan(payload)
    return jsonify(response.model_dump(mode="json")), 200


@coordinator_bp.post("/api/v1/coordinator/swap")
def swap_item():
    """اقتراح حتى 3 بدائل مناسبة لعنصر داخل الباقة ضمن الميزانية المتبقية."""
    try:
        payload = CoordinatorSwapRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_request",
                "message": "valid coordinator swap request is required",
                "details": [],
            }
        ), 400

    response = get_planner_service().swap(payload)
    return jsonify(response.model_dump(mode="json")), 200


@coordinator_bp.post("/api/v1/coordinator/respond")
def respond():
    """إرجاع رد المنسق والتحقق من المدخلات."""
    try:
        payload = CoordinatorRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_request",
                "message": "valid coordinator request is required",
            }
        ), 400

    response = get_coordinator_service().respond(payload)
    return jsonify(response.model_dump(mode="json")), 200
