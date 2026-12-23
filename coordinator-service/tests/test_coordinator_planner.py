"""Tests for Coordinator Phase 1 planner (/health, /plan, /swap) and auth."""

from decimal import Decimal

import pytest

from app import create_app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def make_candidate(
    product_id: int,
    name: str,
    category_id: int,
    category_name: str,
    store_id: int,
    store_name: str,
    price: str,
    *,
    original_price: str | None = None,
    currency: str = "YER",
    district_id: int = 3,
    district_name: str = "الظهار",
    governorate_id: int = 1,
    governorate_name: str = "إب",
    latitude: str | None = "13.966700",
    longitude: str | None = "44.183300",
    quantity: int = 5,
    has_active_offer: bool = False,
    likes_count: int = 10,
    is_verified_store: bool = True,
    description: str = "",
) -> dict:
    return {
        "product_id": product_id,
        "name": name,
        "description": description,
        "category_id": category_id,
        "category_name": category_name,
        "store_id": store_id,
        "store_name": store_name,
        "store_district_id": district_id,
        "store_district_name": district_name,
        "store_governorate_id": governorate_id,
        "store_governorate_name": governorate_name,
        "store_latitude": latitude,
        "store_longitude": longitude,
        "original_price": original_price or price,
        "effective_price": price,
        "currency": currency,
        "quantity": quantity,
        "has_active_offer": has_active_offer,
        "likes_count": likes_count,
        "is_verified_store": is_verified_store,
    }


def sample_active_categories() -> list[dict]:
    return [
        {"id": 1, "name": "حلويات ومخبوزات"},
        {"id": 2, "name": "هدايا وتغليف"},
        {"id": 3, "name": "العناية والجمال"},
        {"id": 4, "name": "الأغذية المنزلية"},
    ]


def test_health_endpoints_return_phase1_orchestrator_status(client, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")

    root_res = client.get("/health")
    assert root_res.status_code == 200
    assert root_res.get_json() == {
        "healthy": True,
        "service": "coordinator-service",
        "engine": "hybrid-constraint-orchestrator-v1",
    }

    api_res = client.get("/api/v1/coordinator/health")
    assert api_res.status_code == 200
    api_data = api_res.get_json()
    assert api_data["healthy"] is True
    assert api_data["service"] == "coordinator-service"
    assert api_data["engine"] == "hybrid-constraint-orchestrator-v1"


def test_plan_selects_valid_bundle_within_budget_from_candidates_only(client):
    candidates = [
        make_candidate(
            12,
            "كيكة خطوبة فانيليا",
            1,
            "حلويات ومخبوزات",
            4,
            "مخبز السعادة",
            "15000.00",
            original_price="18000.00",
            has_active_offer=True,
            description="كيكة خطوبة هادئة بتصميم أنيق",
        ),
        make_candidate(
            15,
            "توزيعات ورد وتغليف خطوبة",
            2,
            "هدايا وتغليف",
            5,
            "لمسة ورد",
            "12000.00",
            description="باقة ورد وتغليف فاخر للخطوبة",
        ),
        make_candidate(
            18,
            "صندوق هدية مطرز مع تغليف فاخر",
            2,
            "هدايا وتغليف",
            6,
            "إبداع اليد",
            "14000.00",
            description="هدية خطوبة مع تغليف فاخر",
        ),
        make_candidate(
            21,
            "بخور عدني ومبخرة ضيافة",
            3,
            "العناية والجمال",
            7,
            "عبير البيت",
            "8000.00",
            description="بخور وعطور ضيافة للمناسبات",
        ),
        # Wrong currency & zero quantity must never be selected
        make_candidate(
            99,
            "كيكة بالريال السعودي",
            1,
            "حلويات ومخبوزات",
            4,
            "مخبز السعادة",
            "50.00",
            currency="SAR",
        ),
        make_candidate(
            100,
            "كيكة نافذة الكمية",
            1,
            "حلويات ومخبوزات",
            4,
            "مخبز السعادة",
            "1000.00",
            quantity=0,
        ),
    ]
    price_by_id = {c["product_id"]: Decimal(c["effective_price"]) for c in candidates}

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "خطوبة",
            "message": "أريد تنسيق حفلة خطوبة هادئة مع ورد وتغليف فاخر",
            "budget": "50000.00",
            "currency": "YER",
            "target_location": {
                "governorate_id": 1,
                "governorate_name": "إب",
                "district_id": 3,
                "district_name": "الظهار",
            },
            "preferences": ["ورد", "تغليف فاخر"],
            "active_categories": sample_active_categories(),
            "candidates": candidates,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["source"] == "coordinator-service"
    assert data["occasion"] == "خطوبة"
    selected = data["selected_items"]
    assert 2 <= len(selected) <= 4

    selected_ids = [item["product_id"] for item in selected]
    assert len(set(selected_ids)) == len(selected_ids)
    assert all(pid in {12, 15, 18, 21} for pid in selected_ids)
    assert 99 not in selected_ids
    assert 100 not in selected_ids

    total = sum(price_by_id[pid] for pid in selected_ids)
    assert total <= Decimal("50000.00")


def test_plan_prioritizes_same_district_over_same_governorate_and_other(client):
    candidates = [
        make_candidate(
            301,
            "كيكة احتفال منزلية",
            1,
            "حلويات ومخبوزات",
            10,
            "متجر بعيد",
            "10000.00",
            district_id=9,
            district_name="السبعين",
            governorate_id=2,
            governorate_name="صنعاء",
            has_active_offer=False,
        ),
        make_candidate(
            302,
            "كيكة احتفال منزلية",
            1,
            "حلويات ومخبوزات",
            11,
            "متجر نفس المحافظة",
            "10000.00",
            district_id=4,
            district_name="المشنة",
            governorate_id=1,
            governorate_name="إب",
            has_active_offer=False,
        ),
        make_candidate(
            303,
            "كيكة احتفال منزلية",
            1,
            "حلويات ومخبوزات",
            12,
            "متجر نفس المديرية",
            "10000.00",
            district_id=3,
            district_name="الظهار",
            governorate_id=1,
            governorate_name="إب",
            has_active_offer=False,
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "عيد ميلاد",
            "message": "كيكة عيد ميلاد",
            "budget": "15000.00",
            "currency": "YER",
            "target_location": {
                "governorate_id": 1,
                "governorate_name": "إب",
                "district_id": 3,
                "district_name": "الظهار",
            },
            "active_categories": sample_active_categories(),
            "candidates": candidates,
        },
    )

    assert response.status_code == 200
    selected = response.get_json()["selected_items"]
    assert len(selected) == 1
    assert selected[0]["product_id"] == 303
    assert selected[0]["geo_priority"] == "same_district"


def test_plan_with_tiny_budget_never_exceeds_budget_and_reports_unfilled_slots(client):
    candidates = [
        make_candidate(
            401,
            "كيكة فاخرة",
            1,
            "حلويات ومخبوزات",
            1,
            "متجر أ",
            "25000.00",
        ),
        make_candidate(
            402,
            "صندوق هدايا صغير",
            2,
            "هدايا وتغليف",
            2,
            "متجر ب",
            "4000.00",
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "تخرج",
            "message": "تخرج بميزانية محدودة",
            "budget": "5000.00",
            "currency": "YER",
            "target_location": {"governorate_id": 1, "district_id": 3},
            "active_categories": sample_active_categories(),
            "candidates": candidates,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    selected_ids = [item["product_id"] for item in data["selected_items"]]
    assert selected_ids == [402]
    assert len(data["unfilled_slots"]) >= 1
    assert all(slot["reason"] for slot in data["unfilled_slots"])


def test_plan_avoids_single_expensive_item_starving_all_other_slots(client):
    candidates = [
        make_candidate(
            501,
            "كيكة ملكية باهظة",
            1,
            "حلويات ومخبوزات",
            1,
            "متجر أ",
            "29000.00",
            likes_count=50,
            has_active_offer=True,
        ),
        make_candidate(
            502,
            "كيكة أنيقة متوسطة",
            1,
            "حلويات ومخبوزات",
            2,
            "متجر ب",
            "12000.00",
        ),
        make_candidate(
            503,
            "صندوق هدية وتغليف",
            2,
            "هدايا وتغليف",
            3,
            "متجر ج",
            "10000.00",
        ),
        make_candidate(
            504,
            "باقة ورد جميلة",
            2,
            "هدايا وتغليف",
            4,
            "متجر د",
            "7000.00",
            description="باقة ورد وتوزيعات للمناسبة",
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "تخرج",
            "message": "تنسيق تخرج متكامل",
            "budget": "30000.00",
            "currency": "YER",
            "target_location": {"governorate_id": 1, "district_id": 3},
            "active_categories": sample_active_categories(),
            "candidates": candidates,
        },
    )

    assert response.status_code == 200
    selected = response.get_json()["selected_items"]
    assert len(selected) == 3
    selected_ids = {item["product_id"] for item in selected}
    assert selected_ids == {502, 503, 504}


def test_swap_excludes_target_and_excluded_ids_and_respects_budget_and_category(client):
    candidates = [
        make_candidate(12, "كيكة حالية", 1, "حلويات ومخبوزات", 1, "مخبز 1", "15000.00"),
        make_candidate(14, "كيكة مستبعدة", 1, "حلويات ومخبوزات", 2, "مخبز 2", "12000.00"),
        make_candidate(
            19,
            "كيكة بديلة نفس المديرية",
            1,
            "حلويات ومخبوزات",
            3,
            "مخبز قريب",
            "16000.00",
            district_id=3,
            governorate_id=1,
            has_active_offer=True,
        ),
        make_candidate(
            20,
            "كيكة بديلة نفس المحافظة",
            1,
            "حلويات ومخبوزات",
            4,
            "مخبز محافظة",
            "14000.00",
            district_id=4,
            governorate_id=1,
        ),
        make_candidate(
            21,
            "كيكة أغلى من المتبقي",
            1,
            "حلويات ومخبوزات",
            5,
            "مخبز غالي",
            "25000.00",
        ),
        make_candidate(
            22,
            "هدية بديلة من تصنيف آخر",
            2,
            "هدايا وتغليف",
            6,
            "متجر هدايا",
            "11000.00",
            district_id=3,
            governorate_id=1,
        ),
        make_candidate(
            23,
            "معمول بديل رابع",
            1,
            "حلويات ومخبوزات",
            7,
            "مخبز بعيد",
            "13000.00",
            district_id=9,
            governorate_id=2,
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/swap",
        json={
            "slot_key": "sweets",
            "target_product_id": 12,
            "category_id": 1,
            "remaining_budget": "17000.00",
            "currency": "YER",
            "target_location": {"governorate_id": 1, "district_id": 3},
            "excluded_product_ids": [14],
            "candidates": candidates,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["slot_key"] == "sweets"
    assert data["source"] == "coordinator-service"
    alts = data["alternatives"]
    assert len(alts) == 3

    alt_ids = [item["product_id"] for item in alts]
    assert 12 not in alt_ids
    assert 14 not in alt_ids
    assert 21 not in alt_ids
    # Same category alternatives must appear before cross-category fallback
    assert alt_ids == [19, 20, 23]
    assert alts[0]["geo_priority"] == "same_district"


def test_internal_auth_protects_plan_and_swap_and_allows_both_health_paths(
    monkeypatch,
):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "demo-secret-key")
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as authed_client:
        assert authed_client.get("/health").status_code == 200
        assert authed_client.get("/api/v1/coordinator/health").status_code == 200

        plan_payload = {
            "occasion": "خطوبة",
            "message": "تنسيق خطوبة",
            "budget": "10000",
            "currency": "YER",
            "candidates": [],
        }
        swap_payload = {
            "slot_key": "sweets",
            "target_product_id": 1,
            "remaining_budget": "10000",
            "currency": "YER",
            "candidates": [],
        }

        assert authed_client.post("/api/v1/coordinator/plan", json=plan_payload).status_code == 401
        assert authed_client.post(
            "/api/v1/coordinator/swap",
            json=swap_payload,
            headers={"X-Internal-Service-Key": "wrong"},
        ).status_code == 401

        assert authed_client.post(
            "/api/v1/coordinator/plan",
            json=plan_payload,
            headers={"X-Internal-Service-Key": "demo-secret-key"},
        ).status_code == 200
        assert authed_client.post(
            "/api/v1/coordinator/swap",
            json=swap_payload,
            headers={"X-Internal-Service-Key": "demo-secret-key"},
        ).status_code == 200


def test_plan_matches_custom_user_items_outside_static_catalog_without_forcing_gifts(client):
    candidates = [
        make_candidate(
            701,
            "فستان كروشيه يدوي",
            8,
            "ملابس وأزياء منزلية",
            21,
            "خيط وإبرة",
            "9500.00",
            description="مشغول يدويًا بخيوط قطنية ناعمة",
        ),
        make_candidate(
            702,
            "قهوة يمنية محمصة",
            9,
            "مشروبات وبن",
            22,
            "محمصة البن",
            "4500.00",
            description="بن يمني فاخر مع مكسرات الضيافة",
        ),
        make_candidate(
            703,
            "بخور عدني فاخر",
            3,
            "العناية والجمال",
            23,
            "دار الطيب",
            "6000.00",
        ),
    ]

    res_crochet = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد فستان كروشيه",
            "budget": "15000.00",
            "currency": "YER",
            "target_location": {"governorate_id": 1, "district_id": 3},
            "active_categories": [
                {"id": 8, "name": "ملابس وأزياء منزلية"},
                {"id": 9, "name": "مشروبات وبن"},
            ],
            "candidates": candidates,
        },
    )
    assert res_crochet.status_code == 200
    crochet_data = res_crochet.get_json()
    assert crochet_data["planning_mode"] == "constraint-solver-fallback"
    assert [item["product_id"] for item in crochet_data["selected_items"]] == [701]
    assert crochet_data["unfilled_slots"] == []

    res_coffee = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد قهوة ومكسرات",
            "budget": "10000.00",
            "currency": "YER",
            "target_location": {"governorate_id": 1, "district_id": 3},
            "candidates": candidates,
        },
    )
    assert res_coffee.status_code == 200
    coffee_data = res_coffee.get_json()
    selected_ids = [item["product_id"] for item in coffee_data["selected_items"]]
    assert 702 in selected_ids
    assert 703 not in selected_ids
    assert all(slot["slot_key"] not in {"gifts", "fragrance"} for slot in coffee_data["unfilled_slots"])


def test_plan_fuzzy_matches_typos_and_does_not_force_gifts_on_grape_leaves(client):
    candidates = [
        make_candidate(
            710,
            "ورق عنب بدبس الرمان",
            4,
            "الأغذية المنزلية",
            30,
            "مطبخ الأسرة",
            "5000.00",
            description="طازج وحامض منزلي",
        ),
        make_candidate(
            711,
            "معمول بالتمر الفاخر",
            1,
            "حلويات ومخبوزات",
            31,
            "مخبز البيت",
            "3500.00",
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "ابحث عن ورق عنب لذيذ",
            "budget": "8000.00",
            "currency": "YER",
            "candidates": candidates,
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert [item["product_id"] for item in data["selected_items"]] == [710]
    assert data["unfilled_slots"] == []

    typo_response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد فستان كروشه",
            "budget": "12000.00",
            "currency": "YER",
            "candidates": [
                make_candidate(
                    712,
                    "فستان كروشيه يدوي",
                    8,
                    "ملابس وأزياء منزلية",
                    32,
                    "خيط وإبرة",
                    "9500.00",
                )
            ],
        },
    )
    assert typo_response.status_code == 200
    typo_data = typo_response.get_json()
    assert [item["product_id"] for item in typo_data["selected_items"]] == [712]


def test_plan_prefers_spatially_clustered_stores_over_distant_scattered_stores(client):
    # Target at (15.320, 44.200) inside district 10. Store A at exact same spot.
    # Store B (close cluster, ~0.2km from Store A) vs Store C (far edge of district, ~18km from Store A).
    candidates = [
        make_candidate(
            801,
            "كيكة مناسبة فاخرة",
            1,
            "حلويات ومخبوزات",
            41,
            "مخبز أ",
            "8000.00",
            district_id=10,
            governorate_id=1,
            latitude="15.320000",
            longitude="44.200000",
            likes_count=10,
        ),
        make_candidate(
            802,
            "صندوق هدية متناسق",
            2,
            "هدايا وتغليف",
            42,
            "متجر قريب جغرافيا",
            "7000.00",
            district_id=10,
            governorate_id=1,
            latitude="15.321000",
            longitude="44.201000",
            likes_count=10,
        ),
        make_candidate(
            803,
            "صندوق هدية متناسق",
            2,
            "هدايا وتغليف",
            43,
            "متجر بعيد متفرق",
            "7000.00",
            district_id=10,
            governorate_id=1,
            latitude="15.480000",
            longitude="44.200000",
            likes_count=10,
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "تخرج",
            "message": "تنسيق هدية وكيك تخرج",
            "budget": "20000.00",
            "currency": "YER",
            "target_location": {
                "governorate_id": 1,
                "district_id": 10,
                "latitude": "15.320000",
                "longitude": "44.200000",
            },
            "candidates": candidates,
        },
    )
    assert response.status_code == 200
    selected_ids = {item["product_id"] for item in response.get_json()["selected_items"]}
    assert selected_ids == {801, 802}


def test_plan_uses_gemini_intent_extractor_and_falls_back_gracefully_on_failure(
    client,
    monkeypatch,
):
    from services import gemini_service as gemini_module
    from services import planner_service as planner_module

    candidates = [
        make_candidate(
            901,
            "ثوب كروشيه مصنوع باليد",
            8,
            "ملابس تراثية",
            51,
            "حرفية البيت",
            "9000.00",
            description="تطريز يدوي فاخر لحفلات التخرج",
        ),
        make_candidate(
            902,
            "تورتة تخرج باللوتس",
            1,
            "حلويات ومخبوزات",
            52,
            "حلويات الأمل",
            "6000.00",
        ),
    ]

    mock_intent = gemini_module.GeminiPlannerIntent(
        occasion_title="حفلة تخرج",
        is_specific_item_request=False,
        slots=[
            gemini_module.GeminiPlanSlot(
                slot_key="sweets",
                slot_label="كيك وحلويات التخرج",
                keywords=["تورته", "كيك", "لوتس"],
                category_hints=["حلويات"],
            ),
            gemini_module.GeminiPlanSlot(
                slot_key="outfit_craft",
                slot_label="مشغولات وكروشيه التخرج",
                keywords=["كروشيه", "ثوب", "تطريز"],
                category_hints=["ملابس", "تراثيه"],
            ),
        ],
        expanded_terms=["تخرج", "فرحه", "يدوي"],
        welcome_summary="اخترنا لكِ باقة تخرج متكاملة تجمع بين الحلى والمشغولات اليدوية.",
    )

    monkeypatch.setattr(
        planner_module,
        "extract_plan_intent_with_gemini",
        lambda **kwargs: mock_intent,
    )

    hybrid_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أجهز لحفلة تخرج لبنت مع لمسة تراثية",
            "budget": "18000.00",
            "currency": "YER",
            "candidates": candidates,
        },
    )
    assert hybrid_res.status_code == 200
    hybrid_data = hybrid_res.get_json()
    assert hybrid_data["planning_mode"] == "hybrid-gemini+solver"
    assert hybrid_data["occasion"] == "حفلة تخرج"
    assert "اخترنا لكِ باقة تخرج متكاملة" in hybrid_data["summary"]
    assert {item["product_id"] for item in hybrid_data["selected_items"]} == {901, 902}

    # Now verify real extract_plan_intent_with_gemini falls back cleanly on timeout/error
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-for-timeout")
    monkeypatch.setenv("LLM_MODEL_NAME", "gemini-2.5-flash")

    class _TimeoutLLM:
        def invoke(self, messages):
            raise TimeoutError("Gemini request timed out")

    monkeypatch.setattr(
        gemini_module,
        "_get_planner_structured_llm",
        lambda api_key, model_name: _TimeoutLLM(),
    )
    assert (
        gemini_module.extract_plan_intent_with_gemini(
            occasion="تخرج",
            message="تنسيق تخرج",
            preferences=[],
            active_categories=[],
        )
        is None
    )


def test_non_json_body_returns_uniform_400_instead_of_415(client):
    res = client.post(
        "/api/v1/coordinator/plan",
        data="not-json",
        content_type="text/plain",
    )
    assert res.status_code == 400
    data = res.get_json()
    assert data["code"] == "invalid_request"


def test_custom_item_slots_do_not_bleed_terms_across_siblings(client):
    candidates = [
        make_candidate(
            950,
            "قهوة يمنية أصيلة",
            9,
            "مشروبات وبن",
            60,
            "محمصة اليمن",
            "4500.00",
            description="بن خولاني محمص",
        ),
        make_candidate(
            951,
            "ضيافة شاي عدني",
            9,
            "مشروبات وبن",
            61,
            "بيت الشاي",
            "3000.00",
            description="مشروبات ضيافة ساخنة",
        ),
    ]

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "",
            "message": "أريد قهوة ومكسرات",
            "budget": "15000.00",
            "currency": "YER",
            "candidates": candidates,
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert [item["product_id"] for item in data["selected_items"]] == [950]
    unfilled_labels = [slot["slot_label"] for slot in data["unfilled_slots"]]
    assert "مكسرات" in unfilled_labels


def test_welcome_summary_rejects_fabricated_numbers_or_currency_prices(client, monkeypatch):
    from services import gemini_service as gemini_module
    from services import planner_service as planner_module

    candidates = [
        make_candidate(
            960,
            "كيكة تخرج منزلية",
            1,
            "حلويات ومخبوزات",
            62,
            "مخبز البيت",
            "7000.00",
        )
    ]

    noisy_intent = gemini_module.GeminiPlannerIntent(
        occasion_title="تخرج",
        is_specific_item_request=True,
        slots=[
            gemini_module.GeminiPlanSlot(
                slot_key="sweets",
                slot_label="كيك التخرج",
                keywords=["كيك", "كيكه"],
                category_hints=["حلويات"],
            )
        ],
        expanded_terms=[],
        welcome_summary="باقة رائعة بسعر 999 ريال فقط!",
    )
    monkeypatch.setattr(
        planner_module,
        "extract_plan_intent_with_gemini",
        lambda **kwargs: noisy_intent,
    )

    response = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "تخرج",
            "message": "أريد كيكة تخرج",
            "budget": "10000.00",
            "currency": "YER",
            "candidates": candidates,
        },
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["planning_mode"] == "hybrid-gemini+solver"
    assert "999" not in data["summary"]
    assert "7000" in data["summary"]


def test_plan_respects_locked_product_ids_and_single_store_preferred(client):
    candidates = [
        # Store 70: Cake + Flowers + Fragrance (slightly lower individual rating, but all in ONE store!)
        make_candidate(
            970,
            "كيكة مناسبات متجر موحد",
            1,
            "حلويات ومخبوزات",
            70,
            "بيت الباقة المتكاملة",
            "8000.00",
            likes_count=5,
        ),
        make_candidate(
            971,
            "باقة ورد متجر موحد",
            2,
            "هدايا وتغليف",
            70,
            "بيت الباقة المتكاملة",
            "6000.00",
            description="باقة ورد وتنسيق زهور",
            likes_count=5,
        ),
        make_candidate(
            972,
            "بخور عدني متجر موحد",
            3,
            "العناية والجمال",
            70,
            "بيت الباقة المتكاملة",
            "5000.00",
            likes_count=5,
        ),
        # Rival higher-liked cake & flowers scattered across Stores 71 and 72
        make_candidate(
            973,
            "كيكة منافسة منفصلة",
            1,
            "حلويات ومخبوزات",
            71,
            "مخبز مستقل",
            "8000.00",
            likes_count=20,
            has_active_offer=True,
            original_price="9500.00",
        ),
        make_candidate(
            974,
            "باقة ورد منافسة منفصلة",
            2,
            "هدايا وتغليف",
            72,
            "محل زهور مستقل",
            "6000.00",
            description="باقة ورد طبيعي",
            likes_count=20,
            has_active_offer=True,
            original_price="7000.00",
        ),
    ]

    single_store_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "خطوبة",
            "message": "تنسيق خطوبة من متجر واحد",
            "budget": "25000.00",
            "currency": "YER",
            "single_store_preferred": True,
            "candidates": candidates,
        },
    )
    assert single_store_res.status_code == 200
    selected_ids = {item["product_id"] for item in single_store_res.get_json()["selected_items"]}
    assert {970, 971, 972}.issubset(selected_ids)

    locked_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "خطوبة",
            "message": "تنسيق خطوبة مع تثبيت الكيكة",
            "budget": "25000.00",
            "currency": "YER",
            "locked_product_ids": [970],
            "excluded_product_ids": [971, 972],
            "candidates": candidates,
        },
    )
    assert locked_res.status_code == 200
    locked_selected = {item["product_id"] for item in locked_res.get_json()["selected_items"]}
    assert 970 in locked_selected
    assert 971 not in locked_selected


def test_plan_supports_cheaper_and_premium_price_modes_and_never_returns_empty_easily(client):
    candidates = [
        make_candidate(980, "كيكة اقتصادية", 1, "حلويات ومخبوزات", 80, "متجر التوفير", "4000.00", likes_count=4),
        make_candidate(981, "كيكة ملكية فاخرة", 1, "حلويات ومخبوزات", 81, "متجر الفخامة", "14000.00", likes_count=30),
        make_candidate(982, "باقة ورد اقتصادية", 2, "هدايا وتغليف", 80, "متجر التوفير", "3500.00", description="ورد وتغليف", likes_count=4),
        make_candidate(983, "باقة ورد ملكية", 2, "هدايا وتغليف", 81, "متجر الفخامة", "11000.00", description="ورد وتغليف فاخر", likes_count=30),
    ]

    cheaper_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "عيد ميلاد",
            "message": "تنسيق عيد ميلاد أرخص",
            "budget": "30000.00",
            "currency": "YER",
            "price_mode": "cheaper",
            "candidates": candidates,
        },
    )
    assert cheaper_res.status_code == 200
    cheaper_ids = {item["product_id"] for item in cheaper_res.get_json()["selected_items"]}
    assert {980, 982}.issubset(cheaper_ids)

    premium_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "عيد ميلاد",
            "message": "تنسيق عيد ميلاد أفخم",
            "budget": "30000.00",
            "currency": "YER",
            "price_mode": "premium",
            "candidates": candidates,
        },
    )
    assert premium_res.status_code == 200
    premium_ids = {item["product_id"] for item in premium_res.get_json()["selected_items"]}
    assert {981, 983}.issubset(premium_ids)

    # Tight budget with an unrelated keyword must still propose an affordable candidate rather than returning []
    tight_res = client.post(
        "/api/v1/coordinator/plan",
        json={
            "occasion": "مناسبة خاصة",
            "message": "أريد تنسيق مناسبة خاصة مميزة",
            "budget": "5000.00",
            "currency": "YER",
            "candidates": candidates,
        },
    )
    assert tight_res.status_code == 200
    tight_selected = tight_res.get_json()["selected_items"]
    assert len(tight_selected) >= 1
    assert tight_selected[0]["product_id"] in {980, 982}
