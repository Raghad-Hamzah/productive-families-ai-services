"""اختبارات الترقية الجديدة: النطق العربي /speak، البدائل الأقرب، مطابقة الصور مع الكتالوج، وأسئلة منصة نتاج."""

from __future__ import annotations

import base64

import pytest

from app import create_app
from schemas.planner import ChatExtractedContext
from services.gemini_service import (
    CHAT_IMAGE_LLM_TIMEOUT_SECONDS,
    CHAT_LLM_TIMEOUT_SECONDS,
    PLANNER_IMAGE_LLM_TIMEOUT_SECONDS,
    PLANNER_LLM_TIMEOUT_SECONDS,
    GeminiChatTurnOutput,
    GeminiPlanSlot,
)
from services.tts_service import TtsUnavailableError, clean_text_for_speech


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def _catalog_candidates():
    return [
        {
            "product_id": 11,
            "name": "كيك شوكولاتة منزلي فاخر",
            "description": "كيك مناسبات طازج بالكريمة",
            "category_id": 1,
            "category_name": "حلويات وكيك",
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
            "quantity": 10,
            "is_verified_store": True,
            "likes_count": 14,
        },
        {
            "product_id": 12,
            "name": "باقة ورد جوري كلاسيكية",
            "description": "تنسيق زهور طبيعية أنيقة",
            "category_id": 2,
            "category_name": "زهور وهدايا",
            "store_id": 11,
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
            "quantity": 15,
            "is_verified_store": True,
            "likes_count": 8,
        },
    ]


def test_clean_text_for_speech_strips_emojis_markdown_and_expands_currencies():
    cleaned = clean_text_for_speech("**مرحبًا بكِ!** السعر 5000 YER أو 50 SAR 🎉 #عروض")
    assert "**" not in cleaned
    assert "🎉" not in cleaned
    assert "#" not in cleaned
    assert "ريال يمني" in cleaned
    assert "ريال سعودي" in cleaned


def test_speak_returns_mp3_audio_and_enforces_validation_and_auth(client, monkeypatch):
    monkeypatch.setattr(
        "routes.coordinator.synthesize_arabic_speech",
        lambda text, voice=None: (b"ID3fake-mp3-audio-stream", "audio/mpeg"),
    )

    ok_resp = client.post("/api/v1/coordinator/speak", json={"text": "أهلًا بكِ في منصة نتاج."})
    assert ok_resp.status_code == 200
    assert ok_resp.mimetype == "audio/mpeg"
    assert ok_resp.data == b"ID3fake-mp3-audio-stream"

    bad_resp = client.post("/api/v1/coordinator/speak", json={"text": "   "})
    assert bad_resp.status_code == 400
    assert bad_resp.get_json()["code"] == "invalid_request"

    monkeypatch.setenv("AI_INTERNAL_TOKEN", "speak-secret")
    assert (
        client.post("/api/v1/coordinator/speak", json={"text": "اختبار"}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/coordinator/speak",
            headers={"X-Internal-Service-Key": "speak-secret"},
            json={"text": "اختبار"},
        ).status_code
        == 200
    )


def test_speak_returns_safe_503_on_tts_failure(client, monkeypatch):
    def _fail(_text, voice=None):
        raise TtsUnavailableError("internal_tts_stacktrace")

    monkeypatch.setattr("routes.coordinator.synthesize_arabic_speech", _fail)
    resp = client.post("/api/v1/coordinator/speak", json={"text": "مرحبًا"})
    assert resp.status_code == 503
    data = resp.get_json()
    assert data["code"] == "service_unavailable"
    assert "internal_tts_stacktrace" not in data["message"]


def test_planner_returns_closest_alternatives_and_message_when_no_exact_match(
    client, monkeypatch
):
    monkeypatch.setattr("services.planner_service.extract_plan_intent_with_gemini", lambda **_k: None)

    resp = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد طابعة ليزر بميزانية 20000 ريال يمني",
            "budget": "20000.00",
            "currency": "YER",
            "candidates": _catalog_candidates(),
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["nearest_match_used"] is True
    assert len(data["selected_items"]) >= 1
    assert "لا تتوفر حاليًا منتجات مطابقة تمامًا" in data["summary"]
    assert "أقرب المنتجات المتوفرة" in data["summary"]


def test_planner_synonyms_match_gato_and_bouquet(client, monkeypatch):
    monkeypatch.setattr("services.planner_service.extract_plan_intent_with_gemini", lambda **_k: None)

    resp = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد جاتوه وبوكيه بميزانية 15000 ريال يمني",
            "budget": "15000.00",
            "currency": "YER",
            "candidates": _catalog_candidates(),
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    selected_ids = {item["product_id"] for item in data["selected_items"]}
    assert selected_ids == {11, 12}


def test_planner_explains_budget_gap_when_cheapest_exceeds_budget(client, monkeypatch):
    monkeypatch.setattr("services.planner_service.extract_plan_intent_with_gemini", lambda **_k: None)

    resp = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "خطوبة",
            "message": "أريد باقة ورد بـ 3000 ريال يمني",
            "budget": "3000.00",
            "currency": "YER",
            "candidates": _catalog_candidates(),
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["selected_items"] == []
    assert "بفارق" in data["summary"]
    assert "أقرب منتج" in data["summary"]


def test_chat_passes_candidates_summary_and_merges_valid_llm_matched_product_ids(
    client, monkeypatch
):
    assert CHAT_LLM_TIMEOUT_SECONDS >= 12.0
    assert CHAT_IMAGE_LLM_TIMEOUT_SECONDS >= 20.0
    assert PLANNER_LLM_TIMEOUT_SECONDS >= 10.0
    assert PLANNER_IMAGE_LLM_TIMEOUT_SECONDS >= 20.0

    captured = {}

    def _fake_chat(**kwargs):
        captured["candidates_summary"] = kwargs.get("candidates_summary")
        return GeminiChatTurnOutput(
            action="plan",
            reply="الصورة تبرز باقة زهور كلاسيكية، وقد طابقتُها مع الكتالوج.",
            extracted_context=ChatExtractedContext(
                occasion="تخرج",
                budget="8000",
                currency="YER",
            ),
            matched_product_ids=[12, 999999],  # 999999 is non-existent and must be ignored
            exact_visual_match_found=True,
            plan_slots=[
                GeminiPlanSlot(
                    slot_key="flowers",
                    slot_label="باقة ورد",
                    keywords=["ورد", "باقة"],
                    category_hints=["زهور"],
                )
            ],
            suggested_replies=["جمّعها من متجر واحد"],
        )

    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", _fake_chat)
    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
    resp = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "أريد مثل الصورة بميزانية 8000 ريال يمني",
            "image_base64": tiny_png,
            "image_mime_type": "image/png",
            "candidates": _catalog_candidates(),
        },
    )
    assert resp.status_code == 200
    assert captured["candidates_summary"] is not None
    assert len(captured["candidates_summary"]) == 2
    data = resp.get_json()
    assert data["action"] == "plan"
    assert [i["product_id"] for i in data["plan"]["selected_items"]] == [12]
    assert 12 in data["extracted_context"]["visually_matched_product_ids"]
    assert 999999 not in data["extracted_context"]["visually_matched_product_ids"]


def test_chat_answers_platform_inquiries_without_forcing_budget_in_gemini_and_fallback(
    client, monkeypatch
):
    # 1. Fallback path: user asks how to open/verify store
    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", lambda **_k: None)
    store_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "كيف أفتح متجر وأوثّقه في منصة نتاج؟",
            "active_categories": [{"id": 1, "name": "حلويات وكيك"}],
            "candidates": _catalog_candidates(),
        },
    )
    assert store_q.status_code == 200
    sq_data = store_q.get_json()
    assert sq_data["action"] == "chat"
    assert sq_data["plan"] is None
    assert sq_data["budget_options"] == []
    assert "حسابي" in sq_data["reply"]
    assert "وثائق التحقق" in sq_data["reply"]

    # 2. Fallback path: categories inquiry lists active categories
    cat_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "ما التصنيفات المتاحة؟",
            "active_categories": [
                {"id": 1, "name": "حلويات وكيك"},
                {"id": 2, "name": "بخور وعطور"},
            ],
            "candidates": _catalog_candidates(),
        },
    )
    assert cat_q.status_code == 200
    cq_data = cat_q.get_json()
    assert cq_data["action"] == "chat"
    assert cq_data["budget_options"] == []
    assert "حلويات وكيك" in cq_data["reply"]

    # 3. Gemini path: is_platform_inquiry=True suppresses budget_options even if candidates exist
    monkeypatch.setattr(
        "services.chat_service.run_conversational_chat_with_gemini",
        lambda **_k: GeminiChatTurnOutput(
            action="chat",
            reply="تدعم منصة نتاج الدفع عند الاستلام والتحويل البنكي بعملتي YER وSAR منفصلتين.",
            extracted_context=ChatExtractedContext(),
            is_platform_inquiry=True,
            suggested_replies=["كيف أفتح متجرًا؟"],
        ),
    )
    pay_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "ما طرق الدفع والعملات؟",
            "candidates": _catalog_candidates(),
        },
    )
    assert pay_q.status_code == 200
    pq_data = pay_q.get_json()
    assert pq_data["action"] == "chat"
    assert pq_data["plan"] is None
    assert pq_data["budget_options"] == []
    assert pq_data["source"] == "gemini"
