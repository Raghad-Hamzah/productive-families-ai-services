"""مسارات خدمة المنسق الذكي."""

from __future__ import annotations

import base64
import binascii
import logging
import os

from flask import Blueprint, Response, jsonify, request
from pydantic import ValidationError

from schemas.coordinator import CoordinatorRequest
from schemas.planner import (
    CoordinatorChatRequest,
    CoordinatorPlanRequest,
    CoordinatorSpeakRequest,
    CoordinatorSwapRequest,
    CoordinatorTranscribeResponse,
)
from services.chat_service import get_chat_service
from services.coordinator_service import get_coordinator_service
from services.gemini_service import (
    EmptyTranscriptError,
    GeminiUnavailableError,
    transcribe_audio_with_gemini,
)
from services.planner_service import ENGINE_NAME, get_planner_service
from services.tts_service import TtsUnavailableError, synthesize_arabic_speech


MAX_AUDIO_BYTES = 10 * 1024 * 1024
SUPPORTED_AUDIO_MIME_TYPES = frozenset(
    {
        "audio/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mp3",
        "audio/mpeg",
        "audio/ogg",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/aac",
        "audio/flac",
    }
)
_AUDIO_EXT_TO_MIME = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}


def _normalize_audio_mime(raw_mime: str | None, filename: str | None = None) -> str | None:
    mime = (raw_mime or "").split(";")[0].strip().lower()
    if mime in SUPPORTED_AUDIO_MIME_TYPES:
        if mime in {"audio/x-wav", "audio/wave"}:
            return "audio/wav"
        if mime == "audio/mp3":
            return "audio/mpeg"
        if mime in {"audio/m4a", "audio/x-m4a"}:
            return "audio/mp4"
        return mime
    if filename:
        _, ext = os.path.splitext(filename.lower())
        if ext in _AUDIO_EXT_TO_MIME and (not mime or mime == "application/octet-stream"):
            return _AUDIO_EXT_TO_MIME[ext]
    return None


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


@coordinator_bp.post("/api/v1/coordinator/transcribe")
def transcribe_audio():
    """تفريغ التسجيل الصوتي باللهجة اليمنية والسعودية والفصحى إلى نص عربي عبر Gemini."""
    audio_bytes: bytes | None = None
    mime_type: str | None = None

    if "audio" in request.files:
        file_storage = request.files["audio"]
        raw_mime = request.form.get("mime_type") or file_storage.mimetype
        mime_type = _normalize_audio_mime(raw_mime, file_storage.filename)
        if mime_type is None:
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "unsupported audio format",
                    "details": [],
                }
            ), 400
        audio_bytes = file_storage.stream.read(MAX_AUDIO_BYTES + 1)
    else:
        json_body = request.get_json(silent=True)
        if not isinstance(json_body, dict):
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "audio file or audio_base64 payload is required",
                    "details": [],
                }
            ), 400

        raw_b64 = json_body.get("audio_base64")
        if not isinstance(raw_b64, str) or not raw_b64.strip():
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "audio_base64 is required",
                    "details": [],
                }
            ), 400

        raw_b64_clean = raw_b64.strip()
        data_mime: str | None = None
        if raw_b64_clean.lower().startswith("data:") and ";base64," in raw_b64_clean:
            header, b64_part = raw_b64_clean.split(";base64,", 1)
            data_mime = header[5:]
            raw_b64_clean = b64_part

        raw_mime = json_body.get("mime_type") if isinstance(json_body.get("mime_type"), str) else data_mime
        mime_type = _normalize_audio_mime(raw_mime)
        if mime_type is None:
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "valid supported mime_type is required",
                    "details": [],
                }
            ), 400

        compact_b64 = "".join(raw_b64_clean.split())
        if len(compact_b64) > (MAX_AUDIO_BYTES * 4 // 3) + 16:
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "audio file exceeds 10 MB limit",
                    "details": [],
                }
            ), 400
        try:
            audio_bytes = base64.b64decode(compact_b64, validate=True)
        except (binascii.Error, ValueError):
            return jsonify(
                {
                    "code": "invalid_request",
                    "message": "invalid base64 audio payload",
                    "details": [],
                }
            ), 400

    if not audio_bytes:
        return jsonify(
            {
                "code": "invalid_request",
                "message": "audio file cannot be empty",
                "details": [],
            }
        ), 400

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        return jsonify(
            {
                "code": "invalid_request",
                "message": "audio file exceeds 10 MB limit",
                "details": [],
            }
        ), 400

    try:
        transcript = transcribe_audio_with_gemini(audio_bytes, mime_type)
    except EmptyTranscriptError:
        return jsonify(
            {
                "code": "invalid_request",
                "message": "no clear speech detected in audio",
                "details": [],
            }
        ), 400
    except GeminiUnavailableError:
        return jsonify(
            {
                "code": "service_unavailable",
                "message": "voice transcription service is temporarily unavailable",
                "details": [],
            }
        ), 503

    payload = CoordinatorTranscribeResponse(text=transcript, source="gemini")
    return jsonify(payload.model_dump(mode="json")), 200


@coordinator_bp.post("/api/v1/coordinator/speak")
def speak_reply():
    """تحويل رد المنسق العربي إلى ملف صوتي عصبي واضح المخارج (audio/mpeg)."""
    try:
        payload = CoordinatorSpeakRequest.model_validate(request.get_json(silent=True))
    except (ValidationError, TypeError):
        return jsonify(
            {
                "code": "invalid_request",
                "message": "valid non-empty text is required",
                "details": [],
            }
        ), 400

    try:
        audio_bytes, mimetype = synthesize_arabic_speech(
            payload.text,
            voice=payload.voice,
        )
    except ValueError:
        return jsonify(
            {
                "code": "invalid_request",
                "message": "text has no speakable content",
                "details": [],
            }
        ), 400
    except TtsUnavailableError:
        return jsonify(
            {
                "code": "service_unavailable",
                "message": "speech synthesis service is temporarily unavailable",
                "details": [],
            }
        ), 503

    return Response(
        audio_bytes,
        status=200,
        mimetype=mimetype,
        headers={
            "Content-Disposition": 'inline; filename="speech.mp3"',
            "X-TTS-Engine": "edge-tts",
        },
    )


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
