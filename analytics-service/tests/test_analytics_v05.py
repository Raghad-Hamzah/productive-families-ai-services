"""اختبارات ترقية التحليلات التشخيصية وتوصيات الإدارة والصياغة الذكية."""

from __future__ import annotations

import pytest

from app import create_app
from schemas.analytics import Recommendation


@pytest.fixture()
def client():
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def _rich_merchant_metrics():
    return {
        "active_products": 6,
        "total_orders": 10,
        "completed_orders": 8,
        "rejected_orders": 0,
        "total_order_value_sar": "450.00",
        "total_order_value_yer": "32000.00",
        "top_products": [],
        "active_offers": 0,
        "low_demand_products": [],
        "participating_campaigns": 1,
        "followers_count": 18,
        "total_likes": 45,
        "top_liked_products": [
            {
                "product_id": 11,
                "product_name": "ورق عنب بدبس الرمان",
                "orders_count": 0,
                "likes_count": 24,
                "has_active_offer": False,
            }
        ],
        "products_by_category": [
            {"category_name": "مأكولات", "products_count": 6},
            {"category_name": "عطور وبخور", "products_count": 0},
        ],
        "category_avg_price_sar": "50.00",
        "store_avg_price_sar": "80.00",
        "category_avg_price_yer": "3000.00",
        "store_avg_price_yer": "4500.00",
    }


def _platform_metrics():
    return {
        "total_stores": 10,
        "approved_stores": 7,
        "pending_stores": 3,
        "total_products": 99,
        "active_offers": 4,
        "total_likes": 240,
        "total_follows": 85,
        "coordinator_sessions_count": 14,
        "top_governorates": [
            {"governorate_name": "إب", "stores_count": 5, "orders_count": 30, "products_count": 50},
            {"governorate_name": "صنعاء", "stores_count": 2, "orders_count": 10, "products_count": 20},
        ],
        "top_categories": [
            {"category_name": "حلويات وكيك", "products_count": 22, "orders_count": 40, "likes_count": 90},
            {"category_name": "بخور وعطور", "products_count": 12, "orders_count": 15, "likes_count": 45},
        ],
    }


def test_merchant_diagnostic_insights_detect_likes_category_and_pricing_without_mixing_currencies(
    client, monkeypatch
):
    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        lambda **_k: None,
    )
    response = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 701, "metrics": _rich_merchant_metrics()},
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "fallback"
    titles = [rec["title"] for rec in data["recommendations"]]
    assert any("الإعجابات" in title for title in titles)
    assert any("تنويع" in title for title in titles)
    assert data["based_on_metrics"]["followers_count"] == 18
    assert data["based_on_metrics"]["total_likes"] == 45
    assert "18" in data["summary"]
    assert "45" in data["summary"]
    assert "مبيعات" not in data["summary"]
    assert len(data["summary"].split()) <= 20
    for rec in data["recommendations"]:
        assert 3 <= len(rec["title"].split()) <= 6
        assert len(rec["recommendation"].split()) <= 15
        assert len(rec["reason"].split()) <= 10
        assert rec["icon_key"] in {"alert", "offer", "stock", "growth", "campaign"}
        assert rec["action_label"]


def test_notification_cards_enforce_word_limits_icons_and_no_sales_focus(client, monkeypatch):
    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        lambda **_k: None,
    )
    metrics = _rich_merchant_metrics()
    metrics["rejected_orders"] = 4
    metrics["total_orders"] = 10
    metrics["completed_orders"] = 6
    metrics["low_demand_products"] = [
        {"product_id": 19, "product_name": "كيك منزلي فاخر بالزعفران", "orders_count": 0}
    ]
    res = client.post(
        "/api/v1/analytics/merchant-insights",
        json={"store_id": 702, "metrics": metrics},
    )
    assert res.status_code == 200
    body = res.get_json()
    assert len(body["summary"].split()) <= 20
    for rec in body["recommendations"]:
        assert 3 <= len(rec["title"].split()) <= 6
        assert len(rec["recommendation"].split()) <= 15
        assert len(rec["reason"].split()) <= 10
        assert rec["icon_key"] in {"alert", "offer", "stock", "growth", "campaign"}
        assert rec["action_label"]
        assert "مبيعات" not in rec["title"]
        assert "مبيعات" not in rec["recommendation"]
        assert "مبيعات" not in rec["reason"]
    rejected_card = next(
        r for r in body["recommendations"] if r["based_on_metrics"] == ["rejected_orders", "total_orders"]
    )
    assert rejected_card["title"] == "ارتفاع الطلبات المرفوضة"
    assert rejected_card["reason"] == "4 طلبات مرفوضة من 10"
    assert rejected_card["icon_key"] == "alert"
    assert rejected_card["action_label"] == "مراجعة الطلبات"

    plat = client.post("/api/v1/analytics/platform-insights", json=_platform_metrics())
    assert plat.status_code == 200
    plat_body = plat.get_json()
    assert len(plat_body["summary"].split()) <= 20
    for rec in plat_body["recommendations"]:
        assert 3 <= len(rec["title"].split()) <= 6
        assert len(rec["recommendation"].split()) <= 15
        assert len(rec["reason"].split()) <= 10
        assert rec["icon_key"] in {"alert", "offer", "stock", "growth", "campaign"}
        assert rec["action_label"]


def test_platform_insights_valid_metrics_fallback(client, monkeypatch):
    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        lambda **_k: None,
    )
    response = client.post(
        "/api/v1/analytics/platform-insights",
        json=_platform_metrics(),
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "fallback"
    assert "99" in data["summary"]
    assert "10" in data["summary"]
    assert len(data["recommendations"]) >= 3
    high_priority = [r for r in data["recommendations"] if r["priority"] == "high"]
    assert high_priority  # 3 pending stores out of 10 (30%) -> high priority


def test_platform_insights_accepts_wrapped_metrics_and_rejects_inconsistent(client, monkeypatch):
    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        lambda **_k: None,
    )
    wrapped = client.post(
        "/api/v1/analytics/platform-insights",
        json={"metrics": _platform_metrics()},
    )
    assert wrapped.status_code == 200

    bad = _platform_metrics()
    bad["approved_stores"] = 8
    bad["pending_stores"] = 5
    invalid_resp = client.post(
        "/api/v1/analytics/platform-insights",
        json=bad,
    )
    assert invalid_resp.status_code == 400
    assert invalid_resp.get_json()["code"] == "invalid_metrics"


def test_platform_insights_enforces_internal_auth(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "analytics-secret-key")
    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        lambda **_k: None,
    )
    unauth = client.post(
        "/api/v1/analytics/platform-insights",
        json=_platform_metrics(),
    )
    assert unauth.status_code == 401

    auth = client.post(
        "/api/v1/analytics/platform-insights",
        headers={"X-Internal-Service-Key": "analytics-secret-key"},
        json=_platform_metrics(),
    )
    assert auth.status_code == 200


def test_analytics_uses_gemini_when_valid_and_falls_back_on_hallucinated_numbers(
    client, monkeypatch
):
    from services.gemini_summary import refine_analytics_with_gemini

    class _FakeResp:
        def __init__(self, text_json: str) -> None:
            self._payload = (
                '{"candidates":[{"content":{"parts":[{"text":'
                + repr(text_json).replace("'", '"')
                + "}]}}]}"
            )
            import json as _json
            self._payload = _json.dumps(
                {"candidates": [{"content": {"parts": [{"text": text_json}]}}]}
            ).encode("utf-8")

        def read(self):
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("SUMMARY_MODEL_NAME", "gemini-flash-lite-latest")

    # 1. Valid grounded Gemini summary
    import json as _json
    valid_llm_json = _json.dumps(
        {
            "summary": "تحليل ذكي: المنصة تضم 10 متاجر و99 منتجًا و240 إعجابًا.",
            "recommendations": [
                {
                    "title": "اعتماد المتاجر المعلّقة",
                    "recommendation": "مراجعة 3 متاجر معلّقة لرفع الطاقة الإنتاجية.",
                    "reason": "تمثل 3 متاجر معلّقة فرصة توسع فورية.",
                    "priority": "high",
                    "based_on_metrics": ["pending_stores"],
                }
            ],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr("urllib.request.urlopen", lambda *_a, **_kw: _FakeResp(valid_llm_json))
    ok_resp = client.post("/api/v1/analytics/platform-insights", json=_platform_metrics())
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()["source"] == "gemini"

    # 2. Ungrounded invented number ("999999") must be rejected silently to deterministic fallback
    hallucinated_json = _json.dumps(
        {
            "summary": "الأرباح بلغت 999999 دولار.",
            "recommendations": [
                Recommendation(
                    title="وهم",
                    recommendation="وهم",
                    reason="وهم",
                    priority="low",
                    based_on_metrics=["total_stores"],
                ).model_dump(mode="json")
            ],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(
        "urllib.request.urlopen", lambda *_a, **_kw: _FakeResp(hallucinated_json)
    )
    assert (
        refine_analytics_with_gemini(
            scope="platform",
            metrics_payload=_platform_metrics(),
            fallback_summary="10 متاجر",
            fallback_recommendations=[
                Recommendation(
                    title="t",
                    recommendation="r",
                    reason="because",
                    priority="low",
                    based_on_metrics=["total_stores"],
                )
            ],
        )
        is None
    )


def test_analytics_fails_over_across_models_and_sets_zero_thinking_budget(
    client, monkeypatch
):
    import json as _json
    from services import gemini_summary

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("SUMMARY_MODEL_NAME", "gemini-flash-lite-latest")

    seen_urls: list[str] = []
    seen_thinking: list[dict | None] = []

    class _FakeOkResp:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def read(self):
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    valid_json = _json.dumps(
        {
            "summary": "تحليل ذكي: المنصة تضم 10 متاجر و99 منتجًا و240 إعجابًا.",
            "recommendations": [
                {
                    "title": "متابعة المتاجر المعلّقة",
                    "recommendation": "مراجعة 3 متاجر معلّقة لزيادة التنوع.",
                    "reason": "تمثل 3 متاجر معلّقة نموًا إضافيًا.",
                    "priority": "high",
                    "based_on_metrics": ["pending_stores"],
                }
            ],
        },
        ensure_ascii=False,
    )

    def _fake_urlopen(req, timeout=None):
        seen_urls.append(req.full_url)
        body = _json.loads(req.data.decode("utf-8"))
        seen_thinking.append(body["generationConfig"].get("thinkingConfig"))
        if len(seen_urls) == 1:
            raise TimeoutError("transient timeout")
        payload = _json.dumps(
            {"candidates": [{"content": {"parts": [{"text": valid_json}]}}]}
        ).encode("utf-8")
        return _FakeOkResp(payload)

    monkeypatch.setattr("urllib.request.urlopen", _fake_urlopen)
    resp = client.post("/api/v1/analytics/platform-insights", json=_platform_metrics())
    assert resp.status_code == 200
    assert resp.get_json()["source"] == "gemini"
    assert "gemini-flash-lite-latest" in seen_urls[0]
    assert "gemini-3.1-flash-lite-preview" in seen_urls[1]
    assert seen_thinking[0] is None
    assert seen_thinking[1] == {"thinkingBudget": 0}


def test_optional_revenue_omitted_campaign_naming_and_zero_edge_cases(
    client, monkeypatch
):
    captured_payloads = []

    def _capture_gemini(**kwargs):
        captured_payloads.append(kwargs.get("metrics_payload"))
        return None

    monkeypatch.setattr(
        "services.analytics_service.refine_analytics_with_gemini",
        _capture_gemini,
    )

    # 1. New store with zero orders and omitted revenue fields
    res = client.post(
        "/api/v1/analytics/merchant-insights",
        json={
            "store_id": 888,
            "metrics": {
                "active_products": 0,
                "total_orders": 0,
                "completed_orders": 0,
                "rejected_orders": 0,
                "active_offers": 0,
                "participating_campaigns": 0,
                "followers_count": 0,
                "total_likes": 0,
            },
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["source"] == "fallback"
    assert "total_order_value_sar" not in captured_payloads[0]
    assert "total_order_value_yer" not in captured_payloads[0]
    all_text = data["summary"] + " " + " ".join(
        f"{r['title']} {r['recommendation']} {r['reason']}"
        for r in data["recommendations"]
    )
    assert "الحملات الموسمية" not in all_text
    assert "حملات المناسبات الخاصة والمواسم" in all_text
    assert "مبيعات" not in all_text
    assert "إيرادات" not in all_text

    # 2. Nullable revenue fields accepted explicitly & empty platform metrics handled safely
    res_null = client.post(
        "/api/v1/analytics/merchant-insights",
        json={
            "store_id": 889,
            "metrics": {
                "active_products": 2,
                "total_orders": 0,
                "total_order_value_sar": None,
                "total_order_value_yer": None,
                "participating_campaigns": 1,
                "active_offers": 1,
            },
        },
    )
    assert res_null.status_code == 200

    res_plat = client.post(
        "/api/v1/analytics/platform-insights",
        json={
            "total_stores": 0,
            "approved_stores": 0,
            "pending_stores": 0,
            "total_products": 0,
            "active_offers": 0,
            "top_governorates": [],
            "top_categories": [],
        },
    )
    assert res_plat.status_code == 200
    plat_data = res_plat.get_json()
    plat_text = " ".join(
        f"{r['title']} {r['recommendation']} {r['reason']}"
        for r in plat_data["recommendations"]
    )
    assert "الحملات الموسمية" not in plat_text
    assert "حملات المناسبات الخاصة والمواسم" in plat_text
