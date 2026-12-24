"""اختبارات الميزات متعددة الوسائط وتفريغ الصوت وتقدير الميزانية ومراعاة الضيوف في المنسق."""

from __future__ import annotations

import base64
import io

import pytest

from app import create_app
from schemas.planner import ChatExtractedContext
from services.gemini_service import (
    EmptyTranscriptError,
    GeminiChatTurnOutput,
    GeminiPlanSlot,
    GeminiUnavailableError,
)


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def _sample_candidates():
    return [
        {
            "product_id": 101,
            "name": "كيك شوكولاتة منزلي فاخر",
            "description": "كيك مناسبات طازج",
            "category_id": 1,
            "category_name": "كيك وحلويات",
            "store_id": 10,
            "store_name": "مطبخ أروى",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "9000.00",
            "effective_price": "7500.00",
            "currency": "YER",
            "has_active_offer": True,
            "offer_id": 1,
            "quantity": 3,
            "is_verified_store": True,
            "likes_count": 12,
        },
        {
            "product_id": 102,
            "name": "كيك فانيليا بسيط",
            "description": "كيك اقتصادي للضيافة",
            "category_id": 1,
            "category_name": "كيك وحلويات",
            "store_id": 11,
            "store_name": "حلويات السعادة",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "5000.00",
            "effective_price": "5000.00",
            "currency": "YER",
            "has_active_offer": False,
            "offer_id": None,
            "quantity": 2,
            "is_verified_store": True,
            "likes_count": 4,
        },
        {
            "product_id": 201,
            "name": "باقة ورد جوري وردي للتخرج",
            "description": "تنسيق ورد طبيعي أنيق",
            "category_id": 2,
            "category_name": "باقات ورد وهدايا",
            "store_id": 12,
            "store_name": "لمسة ورد",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "6000.00",
            "effective_price": "6000.00",
            "currency": "YER",
            "has_active_offer": False,
            "offer_id": None,
            "quantity": 30,
            "is_verified_store": True,
            "likes_count": 9,
        },
        {
            "product_id": 202,
            "name": "باقة ورد أبيض كلاسيكية",
            "description": "تنسيق ورد أبيض للمناسبات",
            "category_id": 2,
            "category_name": "باقات ورد وهدايا",
            "store_id": 13,
            "store_name": "أزهار إب",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "8000.00",
            "effective_price": "8000.00",
            "currency": "YER",
            "has_active_offer": False,
            "offer_id": None,
            "quantity": 8,
            "is_verified_store": True,
            "likes_count": 5,
        },
        {
            "product_id": 301,
            "name": "صينية سمبوسة ومعجنات مشكلة",
            "description": "ضيافة منزلية مقرمشة",
            "category_id": 3,
            "category_name": "معجنات وموالح",
            "store_id": 14,
            "store_name": "مذاق البيت",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "4000.00",
            "effective_price": "4000.00",
            "currency": "YER",
            "has_active_offer": False,
            "offer_id": None,
            "quantity": 25,
            "is_verified_store": True,
            "likes_count": 15,
        },
    ]


def test_transcribe_json_success(client, monkeypatch):
    monkeypatch.setattr(
        "routes.coordinator.transcribe_audio_with_gemini",
        lambda audio_bytes, mime_type: f"أريد خطوبة ({mime_type}, {len(audio_bytes)})",
    )
    raw = b"RIFFdemo-wav-bytes"
    response = client.post(
        "/api/v1/coordinator/transcribe",
        json={
            "audio_base64": base64.b64encode(raw).decode("ascii"),
            "mime_type": "audio/wav",
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "gemini"
    assert "audio/wav" in data["text"]


def test_transcribe_multipart_success(client, monkeypatch):
    monkeypatch.setattr(
        "routes.coordinator.transcribe_audio_with_gemini",
        lambda audio_bytes, mime_type: "بغيت ضيافة رمضان في إب بخمسة عشر ألف يمني",
    )
    response = client.post(
        "/api/v1/coordinator/transcribe",
        data={
            "audio": (io.BytesIO(b"webm-audio-sample"), "voice.webm", "audio/webm;codecs=opus"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "gemini"
    assert "ضيافة رمضان" in data["text"]


def test_transcribe_rejects_empty_unsupported_and_oversized(client):
    empty_resp = client.post(
        "/api/v1/coordinator/transcribe",
        json={"audio_base64": "", "mime_type": "audio/wav"},
    )
    assert empty_resp.status_code == 400
    assert empty_resp.get_json()["code"] == "invalid_request"

    bad_mime_resp = client.post(
        "/api/v1/coordinator/transcribe",
        json={
            "audio_base64": base64.b64encode(b"123").decode("ascii"),
            "mime_type": "text/plain",
        },
    )
    assert bad_mime_resp.status_code == 400
    assert bad_mime_resp.get_json()["code"] == "invalid_request"

    too_large_resp = client.post(
        "/api/v1/coordinator/transcribe",
        data={
            "audio": (io.BytesIO(b"a" * (10 * 1024 * 1024 + 5)), "big.wav", "audio/wav"),
        },
        content_type="multipart/form-data",
    )
    assert too_large_resp.status_code == 400
    assert too_large_resp.get_json()["code"] == "invalid_request"


def test_transcribe_returns_400_on_silent_audio_and_safe_503_when_gemini_unavailable(
    client, monkeypatch
):
    def _empty(_bytes, _mime):
        raise EmptyTranscriptError("silent")

    monkeypatch.setattr("routes.coordinator.transcribe_audio_with_gemini", _empty)
    silent_resp = client.post(
        "/api/v1/coordinator/transcribe",
        json={
            "audio_base64": base64.b64encode(b"abc").decode("ascii"),
            "mime_type": "audio/mp3",
        },
    )
    assert silent_resp.status_code == 400
    assert silent_resp.get_json()["code"] == "invalid_request"

    def _fail(_bytes, _mime):
        raise GeminiUnavailableError("secret_api_key_details")

    monkeypatch.setattr("routes.coordinator.transcribe_audio_with_gemini", _fail)
    response = client.post(
        "/api/v1/coordinator/transcribe",
        json={
            "audio_base64": base64.b64encode(b"abc").decode("ascii"),
            "mime_type": "audio/mp3",
        },
    )
    assert response.status_code == 503
    data = response.get_json()
    assert data["code"] == "service_unavailable"
    assert "secret_api_key_details" not in data["message"]


def test_transcribe_enforces_internal_auth(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "coord-secret-token")
    monkeypatch.setattr(
        "routes.coordinator.transcribe_audio_with_gemini",
        lambda _b, _m: "تم",
    )
    unauth = client.post(
        "/api/v1/coordinator/transcribe",
        json={
            "audio_base64": base64.b64encode(b"abc").decode("ascii"),
            "mime_type": "audio/wav",
        },
    )
    assert unauth.status_code == 401

    auth = client.post(
        "/api/v1/coordinator/transcribe",
        headers={"X-Internal-Service-Key": "coord-secret-token"},
        json={
            "audio_base64": base64.b64encode(b"abc").decode("ascii"),
            "mime_type": "audio/wav",
        },
    )
    assert auth.status_code == 200


def test_chat_estimates_real_budget_options_without_budget(client, monkeypatch):
    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", lambda **_k: None)
    response = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "أريد تنسيق خطوبة ولا أعرف كم تكلف",
            "candidates": _sample_candidates(),
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["action"] == "chat"
    assert data["plan"] is None
    options = data["budget_options"]
    assert len(options) >= 2
    assert options[0]["tier"] == "economic"
    assert options[0]["currency"] == "YER"
    # Cheapest per 3 categories in _sample_candidates(): 4000 + 5000 + 6000 = 15000.00
    assert options[0]["budget"] == "15000.00"
    assert len(data["suggested_replies"]) >= 2
    assert not ({o["prompt"] for o in options} & set(data["suggested_replies"]))


def test_chat_inspiration_image_and_visual_match_boost(client, monkeypatch):
    captured = {}

    def _fake_chat(**kwargs):
        captured["image_base64"] = kwargs.get("image_base64")
        captured["image_mime_type"] = kwargs.get("image_mime_type")
        return GeminiChatTurnOutput(
            action="plan",
            reply="ذوق الصورة ناعم ويجمع بين الورد والكيك.",
            extracted_context=ChatExtractedContext(
                occasion="تخرج",
                budget="18000",
                currency="YER",
            ),
            plan_slots=[
                GeminiPlanSlot(
                    slot_key="flowers",
                    slot_label="باقة ورد",
                    keywords=["ورد", "باقة"],
                    category_hints=["ورد"],
                ),
            ],
            suggested_replies=["اجعل الباقة أرخص"],
        )

    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", _fake_chat)
    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
    response = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "أريد تنسيق تخرج مثل الصورة بميزانية 18000 ريال يمني",
            "image_base64": tiny_png,
            "image_mime_type": "image/png",
            "visually_matched_product_ids": [202],
            "candidates": _sample_candidates(),
        },
    )
    assert response.status_code == 200
    assert captured["image_base64"] == tiny_png
    assert captured["image_mime_type"] == "image/png"

    data = response.get_json()
    assert data["action"] == "plan"
    selected_ids = [item["product_id"] for item in data["plan"]["selected_items"]]
    assert 202 in selected_ids


def test_chat_extracts_guest_count_and_flags_tight_stock(client, monkeypatch):
    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", lambda **_k: None)
    monkeypatch.setattr("services.planner_service.extract_plan_intent_with_gemini", lambda **_k: None)

    response = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "أريد ضيافة عيد ميلاد لـ 20 شخص بميزانية 20000 ريال يمني",
            "candidates": _sample_candidates(),
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["extracted_context"]["guest_count"] == 20
    assert data["action"] == "plan"
    assert "20" in data["plan"]["summary"]
    # Cake items have quantity 2 or 3 (< 20), so a gentle stock note should appear
    assert "ملاحظة توفر الكمية" in data["plan"]["summary"]


def test_chat_rejects_invalid_image_base64(client):
    response = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "نسق مثل الصورة",
            "image_base64": "!!!not-valid-base64!!!",
            "image_mime_type": "image/png",
        },
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_request"
