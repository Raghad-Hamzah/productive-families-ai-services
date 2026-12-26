"""اختبارات الترقية v0.7: المطابقة الفورية للصور، platform_snapshot، voice_mode، وتحسينات edge-tts."""

from __future__ import annotations

import base64

import pytest

from app import create_app
from schemas.planner import ChatExtractedContext
from services.gemini_service import (
    MAX_CANDIDATE_PRODUCTS_IN_PROMPT,
    GeminiChatTurnOutput,
)
from services.tts_service import (
    clean_text_for_speech,
    clear_tts_cache,
    synthesize_arabic_speech,
)


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def _candidates():
    return [
        {
            "product_id": 12,
            "name": "باقة ورد جوري وردي",
            "description": "ورد طبيعي للهدايا",
            "category_id": 2,
            "category_name": "زهور وهدايا",
            "store_id": 10,
            "store_name": "مطبخ أروى",
            "governorate_id": 1,
            "governorate_name": "إب",
            "district_id": 2,
            "district_name": "الظهار",
            "store_latitude": "13.97",
            "store_longitude": "44.17",
            "original_price": "7000.00",
            "effective_price": "6000.00",
            "currency": "YER",
            "has_active_offer": True,
            "offer_id": 1,
            "quantity": 10,
            "is_verified_store": True,
            "likes_count": 20,
        },
        {
            "product_id": 201,
            "name": "كيك شوكولاتة منزلي",
            "description": "كيك مناسبات طازج",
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
            "effective_price": "9000.00",
            "currency": "YER",
            "has_active_offer": False,
            "offer_id": None,
            "quantity": 8,
            "is_verified_store": True,
            "likes_count": 11,
        },
    ]


def _snapshot():
    return {
        "approved_stores_count": 10,
        "active_products_count": 99,
        "active_offers_count": 44,
        "active_campaigns_count": 2,
        "active_campaigns": [
            {"title": "حملة رمضان المبارك"},
            {"title": "عروض تجهيز المناسبات"},
        ],
        "stores": [
            {
                "id": 10,
                "name": "مطبخ أروى",
                "username": "arwa_kitchen",
                "owner_name": "أروى محمد",
                "governorate_name": "إب",
                "district_name": "الظهار",
                "is_verified": True,
                "followers_count": 32,
                "likes_count": 78,
                "active_products_count": 14,
                "active_offers_count": 5,
            }
        ],
        "products": [
            {
                "id": 201,
                "name": "كيك شوكولاتة منزلي",
                "effective_price": "9000.00",
                "currency": "YER",
                "store_name": "مطبخ أروى",
                "likes_count": 11,
            }
        ],
    }


def test_image_upload_without_budget_returns_similar_products_and_ordered_choices(
    client, monkeypatch
):
    monkeypatch.setattr(
        "services.chat_service.run_conversational_chat_with_gemini",
        lambda **_k: GeminiChatTurnOutput(
            action="chat",
            reply="رد عام",
            extracted_context=ChatExtractedContext(),
            matched_product_ids=[12],
            exact_visual_match_found=True,
        ),
    )

    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\nimg").decode("ascii")
    resp = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "",
            "image_base64": tiny_png,
            "image_mime_type": "image/png",
            "visually_matched_product_ids": [201],
            "candidates": _candidates(),
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["action"] == "chat"
    assert data["plan"] is None
    assert data["budget_options"] == []
    assert data["matched_product_ids"] == [201, 12]
    assert data["image_match_mode"] == "similar"
    assert data["suggested_replies"] == [
        "طلب هذه المنتجات فقط",
        "نسّق لي مناسبة حولها",
        "استفسار عن نتاج",
    ]
    assert "1- طلب هذه المنتجات الشبيهة فقط؟" in data["reply"]
    assert "2- أم ننسّق لك باقة لمناسبة متكاملة حولها؟" in data["reply"]

    # Follow-up turn when user selects "طلب هذه المنتجات فقط"
    follow = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "طلب هذه المنتجات فقط",
            "context": {
                "visually_matched_product_ids": data["matched_product_ids"],
            },
            "candidates": _candidates(),
        },
    )
    assert follow.status_code == 200
    f_data = follow.get_json()
    assert f_data["action"] == "chat"
    assert f_data["plan"] is None
    assert f_data["matched_product_ids"] == [201, 12]
    assert "بطاقات المنتجات" in f_data["reply"]


def test_platform_snapshot_queries_store_campaigns_and_stats_without_planning(
    client, monkeypatch
):
    monkeypatch.setattr(
        "services.chat_service.run_conversational_chat_with_gemini",
        lambda **_k: None,
    )

    store_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "كم عدد متابعين وإعجابات متجر @arwa_kitchen؟",
            "platform_snapshot": _snapshot(),
            "candidates": _candidates(),
        },
    )
    assert store_q.status_code == 200
    sq = store_q.get_json()
    assert sq["action"] == "chat"
    assert sq["plan"] is None
    assert sq["budget_options"] == []
    assert "32" in sq["reply"]
    assert "78" in sq["reply"]
    assert "هل تريدين تنسيق مناسبة" not in sq["reply"]

    stats_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "كم عدد المتاجر والمنتجات في نتاج؟",
            "platform_snapshot": _snapshot(),
        },
    )
    assert stats_q.status_code == 200
    stq = stats_q.get_json()
    assert "10" in stq["reply"]
    assert "99" in stq["reply"]

    camp_q = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "ما الحملات الموسمية النشطة حاليًا؟",
            "platform_snapshot": _snapshot(),
        },
    )
    assert camp_q.status_code == 200
    assert "حملة رمضان المبارك" in camp_q.get_json()["reply"]


def test_chat_forwards_snapshot_voice_mode_and_caps_text_candidates_at_15(
    client, monkeypatch
):
    assert MAX_CANDIDATE_PRODUCTS_IN_PROMPT == 15
    captured = {}

    def _fake_chat(**kwargs):
        captured["platform_snapshot"] = kwargs.get("platform_snapshot")
        captured["voice_mode"] = kwargs.get("voice_mode")
        captured["candidates_summary"] = kwargs.get("candidates_summary")
        return GeminiChatTurnOutput(
            action="chat",
            reply="مرحبًا بكِ في نِتاج، كيف أساعدكِ؟",
            extracted_context=ChatExtractedContext(),
            is_platform_inquiry=True,
        )

    many_cands = []
    for idx in range(1, 35):
        cand = dict(_candidates()[0])
        cand["product_id"] = idx
        cand["name"] = f"منتج {idx}"
        many_cands.append(cand)

    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", _fake_chat)
    resp = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "ما هو متجر @arwa_kitchen؟",
            "platform_snapshot": _snapshot(),
            "voice_mode": True,
            "candidates": many_cands,
        },
    )
    assert resp.status_code == 200
    assert captured["voice_mode"] is True
    assert captured["platform_snapshot"]["approved_stores_count"] == 10
    assert len(captured["candidates_summary"]) == 15
    assert "desc" not in captured["candidates_summary"][0]


def test_tts_cleaning_diacritics_lru_cache_and_engine_header(client, monkeypatch):
    clear_tts_cache()
    cleaned = clean_text_for_speech("مرحبًا في نتاج\nمتجر موثق بخصم 5000YER و20SAR 🎉")
    assert "نِتاج" in cleaned
    assert "مَتْجَر" in cleaned
    assert "مُوَثَّق" in cleaned
    assert "5000 ريال يمني" in cleaned
    assert "20 ريال سعودي" in cleaned
    assert "🎉" not in cleaned

    calls = {"count": 0}

    async def _fake_synth(text, voice, *, rate="+8%"):
        calls["count"] += 1
        assert rate == "+8%"
        return b"ID3-cached-mp3-" + text.encode("utf-8")

    monkeypatch.setattr("services.tts_service._synthesize_edge_tts", _fake_synth)

    audio1, mime1 = synthesize_arabic_speech("أهلًا بك في نتاج")
    audio2, mime2 = synthesize_arabic_speech("أهلًا بك في نتاج")
    assert mime1 == "audio/mpeg"
    assert audio1 == audio2
    assert calls["count"] == 1  # Hit LRU cache on second call!

    resp = client.post(
        "/api/v1/coordinator/speak",
        json={"text": "اختبار ترويسة المحرك", "voice": "ar-SA-HamedNeural"},
    )
    assert resp.status_code == 200
    assert resp.mimetype == "audio/mpeg"
    assert resp.headers.get("X-TTS-Engine") == "edge-tts"


def test_yemeni_dialect_understanding_in_fallback_and_planner(client, monkeypatch):
    monkeypatch.setattr("services.chat_service.run_conversational_chat_with_gemini", lambda **_k: None)
    monkeypatch.setattr("services.planner_service.extract_plan_intent_with_gemini", lambda **_k: None)

    resp = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "اشتي عرس في إب الظهار بميزانية 20000 ريال يمني",
            "candidates": _candidates(),
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["action"] == "plan"
    assert data["extracted_context"]["governorate_name"] == "إب"
    assert data["extracted_context"]["district_name"] == "الظهار"
    assert len(data["plan"]["selected_items"]) >= 1


def test_fast_rest_chat_fails_over_on_transient_model_error_and_prompts_msa(
    client, monkeypatch
):
    from services import gemini_service as gemini_module

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL_NAME", "gemini-flash-lite-latest")

    attempted_models: list[str] = []

    def _fake_post(api_key, model_name, payload, *, timeout_sec):
        attempted_models.append(model_name)
        assert "voice_mode" in str(payload["contents"])
        if len(attempted_models) == 1:
            raise TimeoutError("transient 503/timeout")
        assert payload["generationConfig"].get("thinkingConfig") == {"thinkingBudget": 0}
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"action":"chat","reply":"أهلًا بكِ، أنصح باختيار باقة ورد مع عطر راقٍ وتنسيق متناسق.",'
                                    '"extracted_context":{},"is_platform_inquiry":false}'
                                )
                            }
                        ]
                    }
                }
            ]
        }

    gemini_module._planner_llm_clients.clear()
    monkeypatch.setattr(gemini_module, "_post_gemini_rest", _fake_post)

    resp = client.post(
        "/api/v1/coordinator/chat",
        json={
            "message": "اقترح لي فكرة هدية راقية",
            "voice_mode": True,
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["source"] == "gemini"
    assert "أهلًا بكِ" in data["reply"]
    assert attempted_models[0] == "gemini-flash-lite-latest"
    assert attempted_models[1] == "gemini-3.1-flash-lite-preview"
    assert "العربية الفصحى القوية" in gemini_module.CONVERSATIONAL_CHAT_SYSTEM_PROMPT


def test_smart_conversational_fallback_answers_advice_without_saying_idk(
    client, monkeypatch
):
    monkeypatch.setattr(
        "services.chat_service.run_conversational_chat_with_gemini",
        lambda **_k: None,
    )
    resp = client.post(
        "/api/v1/coordinator/chat",
        json={"message": "اقترح لي أفكار لتنسيق هدية جميلة بدون ذكر ميزانية"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["source"] == "fallback"
    assert "لا أعرف" not in data["reply"]
    assert "أنصح" in data["reply"]
