"""Tests for Coordinator Phase 1 planner (/health, /plan, /swap) and auth."""

from decimal import Decimal

import pytest

from app import create_app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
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
