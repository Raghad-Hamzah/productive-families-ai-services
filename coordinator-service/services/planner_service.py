"""محرك تخطيط باقات المناسبات الذكي واستبدال العناصر (Phase 1)."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from itertools import product as cartesian_product

from schemas.planner import (
    ActiveCategoryInput,
    CoordinatorPlanRequest,
    CoordinatorPlanResponse,
    CoordinatorSwapRequest,
    CoordinatorSwapResponse,
    PlannerCandidate,
    SelectedPlanItem,
    SwapAlternative,
    TargetLocation,
    UnfilledSlot,
)


ENGINE_NAME = "hybrid-constraint-orchestrator-v1"
_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


@dataclass(frozen=True)
class SlotDefinition:
    """تعريف عنصر احتياج ضمن المناسبة."""

    slot_key: str
    slot_label: str
    keywords: tuple[str, ...]
    category_hints: tuple[str, ...]


SLOT_CATALOG: dict[str, SlotDefinition] = {
    "sweets": SlotDefinition(
        slot_key="sweets",
        slot_label="حلويات وكيك المناسبة",
        keywords=(
            "كيك",
            "كيكه",
            "جاتو",
            "تورته",
            "حلويات",
            "معمول",
            "كنافه",
            "بقلاوه",
            "شوكولاته",
            "تمر",
            "مخبوزات",
            "حلى",
        ),
        category_hints=("حلويات", "مخبوزات", "ضيافه"),
    ),
    "flowers_decor": SlotDefinition(
        slot_key="flowers_decor",
        slot_label="زهور وتوزيعات",
        keywords=(
            "ورد",
            "زهور",
            "باقه",
            "توزيعات",
            "تنسيق",
            "شموع",
            "شمع",
            "زينه",
            "تزيين",
        ),
        category_hints=("زهور", "ورود", "هدايا", "تغليف"),
    ),
    "gifts": SlotDefinition(
        slot_key="gifts",
        slot_label="هدايا وتغليف",
        keywords=(
            "هديه",
            "هدايا",
            "تغليف",
            "صندوق",
            "بوكس",
            "تطريز",
            "مسبحه",
            "مسابح",
            "اكسسوار",
            "ساعه",
            "حرف",
            "يدوي",
            "مفرش",
        ),
        category_hints=("هدايا", "حرف", "يدويه", "منسوجات", "ملابس"),
    ),
    "fragrance": SlotDefinition(
        slot_key="fragrance",
        slot_label="بخور وعطور الضيافة",
        keywords=(
            "بخور",
            "مبخره",
            "عود",
            "عطر",
            "عطور",
            "مسك",
            "لبان",
            "صابون",
            "عنايه",
            "جمال",
        ),
        category_hints=("عنايه", "جمال", "عطور", "بخور"),
    ),
    "traditional_food": SlotDefinition(
        slot_key="traditional_food",
        slot_label="أطباق ومعجنات ضيافة",
        keywords=(
            "ورق عنب",
            "معجنات",
            "محاشي",
            "فطائر",
            "سمبوسه",
            "اكلات",
            "اغذيه",
            "منزليه",
            "عسل",
            "بهارات",
            "قهوه",
            "ضيافه",
            "تقديم",
        ),
        category_hints=("اغذيه", "اطعمه", "مأكولات", "ضيافه"),
    ),
}


OCCASION_SLOTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("خطوبه", "زفاف", "زواج", "عقد قران", "ملكه", "عرس"),
        ("sweets", "flowers_decor", "gifts", "fragrance"),
    ),
    (
        ("عيد ميلاد", "ميلاد", "تخرج", "نجاح", "مولود"),
        ("sweets", "gifts", "flowers_decor"),
    ),
    (
        ("ضيافه", "زياره", "عزومه", "استقبال", "رمضان", "عيد"),
        ("traditional_food", "sweets", "fragrance"),
    ),
)

DEFAULT_GIFT_SLOTS = ("gifts", "sweets", "fragrance")
DEFAULT_TOP_K_PER_SLOT = 8


def normalize_arabic(text: str) -> str:
    """تطبيع النص العربي لتسهيل مطابقة المعاني واللهجات."""
    if not text:
        return ""
    stripped = "".join(
        ch
        for ch in text.lower()
        if ch != "\u0640" and unicodedata.category(ch) != "Mn"
    )
    return (
        stripped.translate(_DIGIT_MAP)
        .replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ة", "ه")
        .replace("ى", "ي")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )


def _haversine_km(
    lat1: Decimal | None,
    lon1: Decimal | None,
    lat2: Decimal | None,
    lon2: Decimal | None,
) -> float | None:
    if None in (lat1, lon1, lat2, lon2):
        return None
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlambda = math.radians(float(lon2) - float(lon1))
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


class HybridPlannerService:
    """منسق باقات المناسبات الهجين المعتمد على القيود والموقع والميزانية."""

    def plan(self, request: CoordinatorPlanRequest) -> CoordinatorPlanResponse:
        """تخطيط أفضل باقة مناسبة ضمن الميزانية ومن المرشحين الحقيقيين فقط."""
        resolved_occasion = self._resolve_occasion(request.occasion, request.message)
        slots = self._decompose_slots(
            occasion=resolved_occasion,
            message=request.message,
            preferences=request.preferences,
            active_categories=request.active_categories,
            candidates=request.candidates,
        )

        eligible_candidates = [
            item
            for item in request.candidates
            if item.currency == request.currency
            and item.quantity > 0
            and item.effective_price <= request.budget
        ]

        slot_pools: list[tuple[SlotDefinition, list[tuple[PlannerCandidate, float, str, str]]]] = []
        all_query_terms = self._extract_query_terms(
            resolved_occasion,
            request.message,
            request.preferences,
        )

        for slot in slots:
            scored_list: list[tuple[PlannerCandidate, float, str, str]] = []
            for candidate in eligible_candidates:
                relevance = self._slot_relevance(slot, candidate, all_query_terms)
                geo_priority = self._classify_geo_priority(
                    candidate,
                    request.target_location,
                )
                score, reason = self._score_candidate(
                    slot=slot,
                    candidate=candidate,
                    relevance=relevance,
                    geo_priority=geo_priority,
                    target_location=request.target_location,
                    budget=request.budget,
                    slot_count=len(slots),
                )
                if relevance > 0.0:
                    scored_list.append((candidate, score, geo_priority, reason))

            if not scored_list and slot.slot_key == slots[0].slot_key and eligible_candidates:
                # Fallback only within remaining domain-matched items if strict keywords missed
                for candidate in eligible_candidates:
                    geo_priority = self._classify_geo_priority(
                        candidate,
                        request.target_location,
                    )
                    score, reason = self._score_candidate(
                        slot=slot,
                        candidate=candidate,
                        relevance=0.25,
                        geo_priority=geo_priority,
                        target_location=request.target_location,
                        budget=request.budget,
                        slot_count=len(slots),
                    )
                    scored_list.append((candidate, score, geo_priority, reason))

            scored_list.sort(
                key=lambda entry: (
                    entry[1],
                    1 if entry[2] == "same_district" else (0.5 if entry[2] == "same_governorate" else 0),
                    1 if entry[0].has_active_offer else 0,
                    -float(entry[0].effective_price),
                ),
                reverse=True,
            )
            top_pool = scored_list[:6]
            seen_in_pool = {entry[0].product_id for entry in top_pool}
            cheapest_extra = [
                entry
                for entry in sorted(
                    scored_list,
                    key=lambda entry: (entry[0].effective_price, -entry[1]),
                )
                if entry[0].product_id not in seen_in_pool
            ][:2]
            slot_pools.append((slot, (top_pool + cheapest_extra)[:DEFAULT_TOP_K_PER_SLOT]))

        selected_by_slot = self._optimize_bundle(
            slot_pools=slot_pools,
            budget=request.budget,
        )

        selected_items: list[SelectedPlanItem] = []
        unfilled_slots: list[UnfilledSlot] = []
        selected_product_ids = {
            choice[0].product_id for choice in selected_by_slot.values()
        }
        total_spent = sum(
            (choice[0].effective_price for choice in selected_by_slot.values()),
            start=Decimal("0"),
        )
        remaining_budget = request.budget - total_spent

        for slot, pool in slot_pools:
            chosen = selected_by_slot.get(slot.slot_key)
            if chosen is not None:
                cand, score, geo_priority, reason = chosen
                selected_items.append(
                    SelectedPlanItem(
                        slot_key=slot.slot_key,
                        slot_label=slot.slot_label,
                        product_id=cand.product_id,
                        geo_priority=geo_priority,
                        match_reason=reason,
                        score=round(score, 2),
                    )
                )
            else:
                unfilled_slots.append(
                    UnfilledSlot(
                        slot_key=slot.slot_key,
                        slot_label=slot.slot_label,
                        reason=self._explain_unfilled(
                            slot=slot,
                            all_candidates=request.candidates,
                            currency=request.currency,
                            remaining_budget=remaining_budget,
                            selected_product_ids=selected_product_ids,
                            query_terms=all_query_terms,
                        ),
                    )
                )

        summary = self._build_summary(
            occasion=resolved_occasion,
            selected_items=selected_items,
            unfilled_slots=unfilled_slots,
            selected_candidates=[
                selected_by_slot[item.slot_key][0] for item in selected_items
            ],
            total_spent=total_spent,
            budget=request.budget,
            currency=request.currency,
        )

        return CoordinatorPlanResponse(
            occasion=resolved_occasion,
            summary=summary,
            selected_items=selected_items,
            unfilled_slots=unfilled_slots,
            source="coordinator-service",
        )

    def swap(self, request: CoordinatorSwapRequest) -> CoordinatorSwapResponse:
        """اقتراح حتى 3 بدائل متاحة لعنصر واحد ضمن الميزانية المتبقية."""
        excluded = set(request.excluded_product_ids)
        excluded.add(request.target_product_id)

        slot = SLOT_CATALOG.get(
            request.slot_key,
            SlotDefinition(
                slot_key=request.slot_key,
                slot_label=request.slot_key,
                keywords=(),
                category_hints=(),
            ),
        )
        pref_terms = self._extract_query_terms("", "", request.preferences)

        eligible = [
            item
            for item in request.candidates
            if item.product_id not in excluded
            and item.currency == request.currency
            and item.quantity > 0
            and item.effective_price <= request.remaining_budget
        ]

        same_cat_scored: list[tuple[PlannerCandidate, float, str, str]] = []
        other_cat_scored: list[tuple[PlannerCandidate, float, str, str]] = []

        for candidate in eligible:
            same_category = (
                request.category_id is not None
                and candidate.category_id == request.category_id
            )
            geo_priority = self._classify_geo_priority(
                candidate,
                request.target_location,
            )
            relevance = max(
                0.45 if same_category else 0.25,
                self._slot_relevance(slot, candidate, pref_terms),
            )
            score, reason = self._score_candidate(
                slot=slot,
                candidate=candidate,
                relevance=relevance,
                geo_priority=geo_priority,
                target_location=request.target_location,
                budget=request.remaining_budget,
                slot_count=1,
                swap_mode=True,
                same_category=same_category,
            )
            entry = (candidate, score, geo_priority, reason)
            if same_category:
                same_cat_scored.append(entry)
            else:
                other_cat_scored.append(entry)

        def sort_key(entry: tuple[PlannerCandidate, float, str, str]):
            cand, score, geo, _ = entry
            geo_rank = 2 if geo == "same_district" else (1 if geo == "same_governorate" else 0)
            return (
                round(score, 4),
                geo_rank,
                1 if cand.has_active_offer else 0,
                1 if cand.is_verified_store else 0,
                cand.likes_count,
            )

        same_cat_scored.sort(key=sort_key, reverse=True)
        other_cat_scored.sort(key=sort_key, reverse=True)

        combined = (same_cat_scored + other_cat_scored)[:3]
        alternatives = [
            SwapAlternative(
                product_id=cand.product_id,
                geo_priority=geo_priority,
                match_reason=reason,
                score=round(score, 2),
            )
            for cand, score, geo_priority, reason in combined
        ]

        return CoordinatorSwapResponse(
            slot_key=request.slot_key,
            alternatives=alternatives,
            source="coordinator-service",
        )

    @staticmethod
    def _resolve_occasion(occasion: str, message: str) -> str:
        if occasion:
            return occasion
        norm_msg = normalize_arabic(message)
        for keys, _ in OCCASION_SLOTS:
            for key in keys:
                if key in norm_msg:
                    return key
        return "تنسيق مناسبة"

    @classmethod
    def _decompose_slots(
        cls,
        occasion: str,
        message: str,
        preferences: list[str],
        active_categories: list[ActiveCategoryInput],
        candidates: list[PlannerCandidate],
    ) -> list[SlotDefinition]:
        combined_text = normalize_arabic(
            " ".join([occasion, message, *preferences])
        )

        selected_keys: list[str] = []
        for triggers, blueprint_keys in OCCASION_SLOTS:
            if any(trigger in combined_text for trigger in triggers):
                selected_keys = list(blueprint_keys)
                break

        if not selected_keys:
            matched_keys: list[str] = []
            for key, slot in SLOT_CATALOG.items():
                if any(kw in combined_text for kw in slot.keywords):
                    matched_keys.append(key)
            selected_keys = matched_keys[:4] if matched_keys else list(DEFAULT_GIFT_SLOTS)

        # Ensure any explicit user slot keyword not already included is prioritized
        for key, slot in SLOT_CATALOG.items():
            if key not in selected_keys and any(kw in combined_text for kw in slot.keywords):
                if len(selected_keys) < 4:
                    selected_keys.append(key)
                else:
                    selected_keys[-1] = key

        # Keep slots well aligned with active categories if any exist, while keeping 2..4 slots
        cat_names_norm = " ".join(
            normalize_arabic(cat.name) for cat in active_categories
        )
        candidate_cats_norm = " ".join(
            normalize_arabic(c.category_name + " " + c.name) for c in candidates
        )
        available_space = f"{cat_names_norm} {candidate_cats_norm}".strip()

        ordered = [SLOT_CATALOG[key] for key in selected_keys]
        if available_space:
            ordered.sort(
                key=lambda s: any(
                    hint in available_space
                    for hint in (*s.category_hints, *s.keywords[:4])
                ),
                reverse=True,
            )

        return ordered[:4] if len(ordered) >= 2 else [
            SLOT_CATALOG[k] for k in DEFAULT_GIFT_SLOTS[:2]
        ]

    @staticmethod
    def _extract_query_terms(
        occasion: str,
        message: str,
        preferences: list[str],
    ) -> set[str]:
        raw = normalize_arabic(" ".join([occasion, message, *preferences]))
        tokens = {
            token
            for token in re.split(r"[\s،,;:.!?()\[\]\"'\-]+", raw)
            if len(token) >= 2
        }
        return tokens

    @staticmethod
    def _slot_relevance(
        slot: SlotDefinition,
        candidate: PlannerCandidate,
        query_terms: set[str],
    ) -> float:
        text = normalize_arabic(
            f"{candidate.name} {candidate.description} {candidate.category_name}"
        )
        cat_norm = normalize_arabic(candidate.category_name)

        slot_hits = sum(1 for kw in slot.keywords if kw in text)
        cat_hits = sum(1 for hint in slot.category_hints if hint in cat_norm)
        pref_hits = sum(1 for term in query_terms if term in text)

        if slot_hits == 0 and cat_hits == 0:
            return 0.0

        score = min(1.0, 0.35 + 0.18 * slot_hits + 0.22 * cat_hits + 0.12 * pref_hits)
        return score

    @staticmethod
    def _classify_geo_priority(
        candidate: PlannerCandidate,
        target: TargetLocation | None,
    ) -> str:
        if target is None:
            return "other"

        if (
            target.district_id is not None
            and candidate.store_district_id == target.district_id
        ):
            return "same_district"

        if target.district_name and candidate.store_district_name:
            if normalize_arabic(candidate.store_district_name) == normalize_arabic(
                target.district_name
            ):
                return "same_district"

        if (
            target.governorate_id is not None
            and candidate.store_governorate_id == target.governorate_id
        ):
            return "same_governorate"

        if target.governorate_name and candidate.store_governorate_name:
            if normalize_arabic(candidate.store_governorate_name) == normalize_arabic(
                target.governorate_name
            ):
                return "same_governorate"

        return "other"

    @staticmethod
    def _score_candidate(
        slot: SlotDefinition,
        candidate: PlannerCandidate,
        relevance: float,
        geo_priority: str,
        target_location: TargetLocation | None,
        budget: Decimal,
        slot_count: int,
        swap_mode: bool = False,
        same_category: bool = False,
    ) -> tuple[float, str]:
        semantic_score = 0.36 * relevance
        if swap_mode and same_category:
            semantic_score += 0.06

        if geo_priority == "same_district":
            geo_score = 0.34
        elif geo_priority == "same_governorate":
            geo_score = 0.20
        else:
            geo_score = 0.05

        dist_km = None
        if target_location is not None:
            dist_km = _haversine_km(
                target_location.latitude,
                target_location.longitude,
                candidate.store_latitude,
                candidate.store_longitude,
            )
            if dist_km is not None:
                geo_score += max(0.0, 0.04 * math.exp(-dist_km / 10.0))

        offer_score = 0.0
        if candidate.has_active_offer:
            offer_score = 0.07
            if (
                candidate.original_price > 0
                and candidate.effective_price < candidate.original_price
            ):
                offer_score += 0.02

        verified_score = 0.06 if candidate.is_verified_store else 0.0
        likes_score = min(0.04, candidate.likes_count * 0.004)

        budget_fit = 0.0
        if budget > 0:
            fair_share = budget / max(1, slot_count)
            if candidate.effective_price <= fair_share:
                budget_fit = 0.07
            elif candidate.effective_price <= budget:
                budget_fit = 0.03

        total = min(
            0.99,
            max(
                0.01,
                semantic_score
                + geo_score
                + offer_score
                + verified_score
                + likes_score
                + budget_fit,
            ),
        )

        reasons: list[str] = []
        if swap_mode and same_category:
            reasons.append("بديل من نفس التصنيف ضمن الميزانية المتبقية")
        elif swap_mode:
            reasons.append("بديل متاح ضمن الميزانية المتبقية")

        if geo_priority == "same_district":
            reasons.append("متجر قريب في نفس المديرية")
        elif geo_priority == "same_governorate":
            reasons.append("متجر في نفس المحافظة")
        else:
            reasons.append("متاح ضمن المتاجر المعتمدة")

        if candidate.has_active_offer:
            reasons.append("يستفيد من عرض نشط")
        if candidate.is_verified_store:
            reasons.append("متجر موثّق")
        if not swap_mode and relevance >= 0.55:
            reasons.append(f"تطابق قوي مع {slot.slot_label}")

        return total, "، ".join(reasons)

    @staticmethod
    def _optimize_bundle(
        slot_pools: list[tuple[SlotDefinition, list[tuple[PlannerCandidate, float, str, str]]]],
        budget: Decimal,
    ) -> dict[str, tuple[PlannerCandidate, float, str, str]]:
        """اختيار أفضل توليفة من العناصر لا تتجاوز الميزانية وتوازن بين العدد والتنوع والقرب."""
        options_per_slot: list[list[tuple[str, tuple[PlannerCandidate, float, str, str] | None]]] = []
        for slot, pool in slot_pools:
            choices: list[tuple[str, tuple[PlannerCandidate, float, str, str] | None]] = [
                (slot.slot_key, item) for item in pool
            ]
            choices.append((slot.slot_key, None))
            options_per_slot.append(choices)

        best_key: tuple[int, int, float, Decimal] | None = None
        best_assignment: dict[str, tuple[PlannerCandidate, float, str, str]] = {}

        for combo in cartesian_product(*options_per_slot):
            picked: dict[str, tuple[PlannerCandidate, float, str, str]] = {}
            used_product_ids: set[int] = set()
            used_categories: set[int] = set()
            used_stores: set[int] = set()
            total_cost = Decimal("0")
            score_sum = 0.0
            duplicate_product = False

            for slot_key, entry in combo:
                if entry is None:
                    continue
                cand, score, geo, _ = entry
                if cand.product_id in used_product_ids:
                    duplicate_product = True
                    break
                total_cost += cand.effective_price
                if total_cost > budget:
                    duplicate_product = True
                    break
                used_product_ids.add(cand.product_id)
                used_categories.add(cand.category_id)
                used_stores.add(cand.store_id)
                picked[slot_key] = entry
                score_sum += score
                if geo == "same_district":
                    score_sum += 0.03

            if duplicate_product:
                continue

            filled_count = len(picked)
            distinct_categories = len(used_categories)
            diversity_bonus = 0.02 * len(used_stores) if filled_count > 1 else 0.0
            candidate_key = (
                filled_count,
                distinct_categories,
                round(score_sum + diversity_bonus, 6),
                -total_cost,
            )

            if best_key is None or candidate_key > best_key:
                best_key = candidate_key
                best_assignment = picked

        return best_assignment

    @classmethod
    def _explain_unfilled(
        cls,
        slot: SlotDefinition,
        all_candidates: list[PlannerCandidate],
        currency: str,
        remaining_budget: Decimal,
        selected_product_ids: set[int],
        query_terms: set[str],
    ) -> str:
        matching_any = [
            cand
            for cand in all_candidates
            if cand.currency == currency
            and cand.quantity > 0
            and cand.product_id not in selected_product_ids
            and cls._slot_relevance(slot, cand, query_terms) > 0
        ]
        if not matching_any:
            return f"لا توجد منتجات متاحة حاليًا في الكتالوج تغطي عنصر «{slot.slot_label}» بعملة {currency}."

        cheapest = min(c.effective_price for c in matching_any)
        if cheapest > remaining_budget:
            return (
                f"أقل سعر متاح لعنصر «{slot.slot_label}» هو {cheapest} {currency}، "
                f"ويتجاوز المتبقي من الميزانية ({remaining_budget} {currency})."
            )
        return f"تعذر تضمين «{slot.slot_label}» ضمن القيود الحالية للباقة."

    @staticmethod
    def _build_summary(
        occasion: str,
        selected_items: list[SelectedPlanItem],
        unfilled_slots: list[UnfilledSlot],
        selected_candidates: list[PlannerCandidate],
        total_spent: Decimal,
        budget: Decimal,
        currency: str,
    ) -> str:
        if not selected_items:
            return (
                f"لم يتم العثور على منتجات متاحة ضمن ميزانية {budget} {currency} "
                f"لتنسيق «{occasion}»."
            )

        distinct_stores = len({c.store_id for c in selected_candidates})
        offers_count = sum(1 for c in selected_candidates if c.has_active_offer)
        savings = sum(
            (
                max(Decimal("0"), c.original_price - c.effective_price)
                for c in selected_candidates
                if c.has_active_offer
            ),
            start=Decimal("0"),
        )
        same_district_count = sum(
            1 for item in selected_items if item.geo_priority == "same_district"
        )

        parts = [
            f"تم تنسيق باقة «{occasion}» من {len(selected_items)} منتجات عبر {distinct_stores} أسر منتجة بإجمالي {total_spent} {currency} من أصل {budget} {currency}"
        ]
        if same_district_count:
            parts.append(f"مع أولوية القرب الجغرافي ({same_district_count} في نفس المديرية)")
        if offers_count:
            parts.append(f"والاستفادة من {offers_count} عروض نشطة (توفير {savings} {currency})")
        if unfilled_slots:
            parts.append(f"وتبقّى {len(unfilled_slots)} عناصر غير مغطاة ضمن الميزانية")

        return "، ".join(parts) + "."


_planner_service = HybridPlannerService()


def get_planner_service() -> HybridPlannerService:
    """إرجاع خدمة تخطيط باقات المناسبات المشتركة."""
    return _planner_service
