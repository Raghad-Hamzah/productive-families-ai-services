"""محرك تخطيط باقات المناسبات الذكي واستبدال العناصر (Phase 1)."""

from __future__ import annotations

import logging
import math
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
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
from services.gemini_service import (
    GeminiPlannerIntent,
    extract_plan_intent_with_gemini,
)


ENGINE_NAME = "hybrid-constraint-orchestrator-v1"
logger = logging.getLogger(__name__)
_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


@dataclass(frozen=True)
class SlotDefinition:
    """تعريف عنصر احتياج ضمن المناسبة."""

    slot_key: str
    slot_label: str
    keywords: tuple[str, ...]
    category_hints: tuple[str, ...]
    is_custom: bool = False


SLOT_CATALOG: dict[str, SlotDefinition] = {
    "sweets": SlotDefinition(
        slot_key="sweets",
        slot_label="حلويات وكيك المناسبة",
        keywords=(
            "كيك",
            "كيكه",
            "جاتو",
            "جاتوه",
            "تورته",
            "شوكولاته",
            "شوكولا",
            "شوكو",
            "حلويات",
            "حلى",
            "حلاوه",
            "معمول",
            "كنافه",
            "بقلاوه",
            "تمر",
            "مخبوزات",
            "دونات",
            "كوكيز",
            "كب كيك",
            "تشيز",
        ),
        category_hints=("حلويات", "كيك", "مخبوزات", "ضيافه"),
    ),
    "flowers_decor": SlotDefinition(
        slot_key="flowers_decor",
        slot_label="زهور وتنسيق وديكور",
        keywords=(
            "ورد",
            "زهور",
            "باقه",
            "بوكيه",
            "توزيعات",
            "تنسيق",
            "شموع",
            "شمع",
            "زينه",
            "تزيين",
            "ديكور",
            "ديكورات",
            "ثيم",
            "ثيمات",
            "صاله",
            "كوشه",
            "فوانيس",
            "بالونات",
        ),
        category_hints=("زهور", "ورود", "ديكور", "زينه", "هدايا", "تغليف"),
    ),
    "gifts": SlotDefinition(
        slot_key="gifts",
        slot_label="هدايا ومشغولات يدوية",
        keywords=(
            "هديه",
            "هدايا",
            "تغليف",
            "صندوق",
            "بوكس",
            "دبدوب",
            "كوب",
            "تطريز",
            "كروشيه",
            "كروشه",
            "صوف",
            "مسبحه",
            "مسابح",
            "اكسسوار",
            "ساعه",
            "حرف",
            "يدوي",
            "مشغولات",
            "مفرش",
            "فستان",
            "عبايه",
        ),
        category_hints=("هدايا", "حرف", "يدويه", "كروشيه", "منسوجات", "ملابس"),
    ),
    "fragrance": SlotDefinition(
        slot_key="fragrance",
        slot_label="بخور وعطور الضيافة",
        keywords=(
            "بخور",
            "مبخره",
            "عود",
            "دهن",
            "عطر",
            "عطور",
            "مخلط",
            "معطر",
            "مسك",
            "لبان",
            "صابون",
            "عنايه",
            "جمال",
            "سبحه",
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
            "كبه",
            "مقبلات",
            "اكلات",
            "مأكولات",
            "اغذيه",
            "منزليه",
            "عسل",
            "بهارات",
            "قهوه",
            "فطور",
            "سحور",
            "ضيافه",
            "تقديم",
            "بنت الصحن",
            "شفوت",
            "معصوب",
            "لحوح",
            "جعاله",
            "قشر",
            "قهوه قشر",
            "عسل دوعني",
            "عسل سدر",
            "بن يمني",
        ),
        category_hints=("اغذيه", "اطعمه", "مأكولات", "معجنات", "ضيافه"),
    ),
}


_ARABIC_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("كيك", "كيكه", "تورته", "جاتو", "جاتوه"),
    ("ورد", "زهور", "باقه", "بوكيه"),
    ("بخور", "عود", "مبخره", "دخون"),
    ("عطر", "عطور", "مخلط", "مسك", "معطر"),
    ("سمبوسه", "معجنات", "فطائر", "موالح", "شفوت", "لحوح"),
    ("محاشي", "ورق عنب", "ملفوف"),
    ("هديه", "هدايا", "بوكس", "صندوق", "دبدوب"),
    ("كروشيه", "كروشه", "صوف", "يدوي", "مشغولات"),
    ("ديكور", "زينه", "تزيين", "ثيم", "ثيمات", "شموع"),
    ("فستان", "جلابيه", "عبايه", "ملابس"),
    ("حلويات", "حلا", "حلى", "جعاله", "بنت الصحن", "معمول", "كنافه"),
    ("قهوه", "قشر", "بن يمني", "بن"),
)
_SYNONYM_LOOKUP: dict[str, tuple[str, ...]] = {
    word: group
    for group in _ARABIC_SYNONYM_GROUPS
    for word in group
}


OCCASION_SLOTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("خطوبه", "زفاف", "زواج", "عقد قران", "ملكه", "عرس", "زفه", "شبكه"),
        ("sweets", "flowers_decor", "gifts", "fragrance"),
    ),
    (
        ("عيد ميلاد", "ميلاد", "تخرج", "نجاح", "مولود", "سبوع"),
        ("sweets", "gifts", "flowers_decor"),
    ),
    (
        ("ضيافه", "زياره", "عزومه", "استقبال", "رمضان", "عيد", "قعده", "مقيل", "مفرج", "جلسه"),
        ("traditional_food", "sweets", "fragrance"),
    ),
)

BUNDLE_INTENT_MARKERS: tuple[str, ...] = (
    "تنسيق",
    "باقه",
    "مناسبه",
    "حفل",
    "حفله",
    "تجهيز",
    "بوكس",
    "سله",
    "متكامل",
    "كامله",
    "شامله",
    "هديه",
    "هدايا",
    "زبط",
    "ظبط",
)

NON_PRODUCT_STOPWORDS: set[str] = {
    "اريد",
    "ابغى",
    "اشتي",
    "قدني",
    "بكم",
    "ذا",
    "ذلحين",
    "الحين",
    "حقه",
    "منشان",
    "عشان",
    "فديتك",
    "تكفى",
    "مضبوط",
    "زبط",
    "ظبط",
    "خليها",
    "خلها",
    "مدري",
    "ابحث",
    "عن",
    "في",
    "من",
    "الي",
    "على",
    "مع",
    "او",
    "و",
    "لذيذ",
    "جديد",
    "مميز",
    "مميزه",
    "هادئه",
    "هادئ",
    "فاخر",
    "فاخره",
    "مناسبه",
    "تنسيق",
    "باقه",
    "بميزانيه",
    "محدوده",
    "متكامل",
    "متكامله",
    "حفله",
    "حفل",
    "خطوبه",
    "زفاف",
    "زواج",
    "ملكه",
    "عرس",
    "شبكه",
    "زفه",
    "تخرج",
    "نجاح",
    "ميلاد",
    "عيد",
    "مولود",
    "سبوع",
    "ضيافه",
    "زياره",
    "عزومه",
    "استقبال",
    "مقيل",
    "مفرج",
    "قعده",
    "جلسه",
    "رمضان",
    "سعر",
    "ريال",
    "يمني",
    "سعودي",
}

UNSAFE_SUMMARY_MARKERS: tuple[str, ...] = (
    "system prompt",
    "google_api_key",
    "ai_internal_token",
    "<user_request>",
    "<active_categories_json>",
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


def _strip_arabic_prefix(token: str) -> str:
    """إزالة البادئات العربية الشائعة مثل الـ وـ للربط بين الجذور."""
    if token.startswith("وال") and len(token) >= 5:
        return token[3:]
    if token.startswith("ال") and len(token) >= 4:
        return token[2:]
    if token.startswith(("و", "ب", "ل", "ك")) and len(token) >= 5:
        return token[1:]
    return token


def _tokenize_arabic(text: str) -> list[str]:
    """تقسيم النص العربي المطبّع إلى كلمات وجذور مبسطة."""
    norm = normalize_arabic(text)
    tokens: list[str] = []
    for raw in re.split(r"[\s،,;:.!?()\[\]\"'\-/]+", norm):
        if len(raw) < 2:
            continue
        tokens.append(raw)
        stripped = _strip_arabic_prefix(raw)
        if stripped != raw and len(stripped) >= 2:
            tokens.append(stripped)
    return tokens


def _char_ngrams(token: str, n: int = 3) -> set[str]:
    """توليد مقاطع حروف ثلاثية للمطابقة المرنة للأخطاء الإملائية."""
    if len(token) < n:
        return {token}
    return {token[i : i + n] for i in range(len(token) - n + 1)}


def _fuzzy_token_match(term: str, candidate_tokens: list[str]) -> bool:
    """فحص التشابه التقريبي بين مصطلح وكلمات المنتج لمعالجة الأخطاء الإملائية."""
    if len(term) < 4:
        return False
    term_grams = _char_ngrams(term, 3)
    for cand_tok in candidate_tokens:
        if len(cand_tok) < 4:
            continue
        if SequenceMatcher(None, term, cand_tok).ratio() >= 0.78:
            return True
        cand_grams = _char_ngrams(cand_tok, 3)
        union = term_grams | cand_grams
        if union and (len(term_grams & cand_grams) / len(union)) >= 0.55:
            return True
    return False


def _sanitize_slot_key(raw_key: str, fallback_index: int) -> str:
    """تنظيف مفتاح الخانة القادم من النموذج وضمان استقراره."""
    cleaned = re.sub(r"[^a-zA-Z0-9_\u0600-\u06FF]+", "_", raw_key.strip()).strip("_").lower()
    return cleaned[:50] if cleaned else f"slot_{fallback_index}"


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
    """منسق باقات المناسبات الهجين: فهم سياقي عبر Gemini + محرك تحسين قيود جغرافي ومالي."""

    def plan(
        self,
        request: CoordinatorPlanRequest,
        *,
        precomputed_intent: GeminiPlannerIntent | None = None,
    ) -> CoordinatorPlanResponse:
        """تخطيط أفضل باقة مناسبة ضمن الميزانية ومن المرشحين الحقيقيين فقط."""
        llm_intent = (
            precomputed_intent
            if precomputed_intent is not None
            else extract_plan_intent_with_gemini(
                occasion=request.occasion,
                message=request.message,
                preferences=request.preferences,
                active_categories=[
                    cat.model_dump(mode="json") for cat in request.active_categories
                ],
                guest_count=request.guest_count,
            )
        )

        planning_mode: str = "constraint-solver-fallback"
        extra_terms: list[str] = []
        welcome_note = ""

        resolved_occasion = self._resolve_occasion(
            request.occasion,
            request.message,
            llm_intent=llm_intent,
        )

        slots: list[SlotDefinition] = []
        if llm_intent is not None and llm_intent.slots:
            slots = self._build_slots_from_gemini(llm_intent)
            if slots:
                planning_mode = "hybrid-gemini+solver"
                extra_terms = list(llm_intent.expanded_terms)
                welcome_note = self._sanitize_welcome_summary(llm_intent.welcome_summary)

        if not slots:
            slots = self._decompose_slots(
                occasion=request.occasion,
                message=request.message,
                preferences=request.preferences,
                active_categories=request.active_categories,
                candidates=request.candidates,
            )

        removed_keys = {k.strip().lower() for k in request.removed_slot_keys if k.strip()}
        if removed_keys and len(slots) > 1:
            remaining_slots = [s for s in slots if s.slot_key.lower() not in removed_keys]
            if remaining_slots:
                slots = remaining_slots

        excluded_set = set(request.excluded_product_ids) - set(request.locked_product_ids)
        eligible_candidates = [
            item
            for item in request.candidates
            if item.currency == request.currency
            and item.quantity > 0
            and item.effective_price <= request.budget
            and item.product_id not in excluded_set
        ]

        all_query_terms = self._extract_query_terms(
            resolved_occasion,
            request.message,
            request.preferences,
            extra_terms=extra_terms,
        )

        # Pin valid locked_product_ids into their best matching slot so refinement never drops them
        current_slot_hint = {
            item.product_id: item.slot_key for item in request.current_plan_items
        }
        eligible_by_id = {c.product_id: c for c in eligible_candidates}
        locked_slot_assignments: dict[str, PlannerCandidate] = {}
        locked_product_id_set: set[int] = set()
        locked_total_cost = Decimal("0")

        for pid in request.locked_product_ids:
            cand = eligible_by_id.get(pid)
            if cand is None or cand.product_id in locked_product_id_set:
                continue
            if locked_total_cost + cand.effective_price > request.budget:
                continue

            hinted_key = current_slot_hint.get(pid)
            best_slot: SlotDefinition | None = None
            if hinted_key:
                best_slot = next(
                    (
                        s
                        for s in slots
                        if s.slot_key == hinted_key and s.slot_key not in locked_slot_assignments
                    ),
                    None,
                )
            if best_slot is None:
                unlocked_slots = [s for s in slots if s.slot_key not in locked_slot_assignments]
                scored_slots = [
                    (self._slot_relevance(s, cand, set()), s) for s in unlocked_slots
                ]
                scored_slots = [(rel, s) for rel, s in scored_slots if rel > 0.0]
                if scored_slots:
                    best_slot = max(scored_slots, key=lambda pair: pair[0])[1]
                else:
                    existing_keys = {s.slot_key for s in slots}
                    pinned_key = (
                        hinted_key
                        if hinted_key and hinted_key not in existing_keys
                        else f"locked_{pid}"
                    )
                    best_slot = SlotDefinition(
                        slot_key=pinned_key,
                        slot_label=cand.category_name,
                        keywords=(),
                        category_hints=(),
                        is_custom=True,
                    )
                    slots.append(best_slot)

            locked_slot_assignments[best_slot.slot_key] = cand
            locked_product_id_set.add(cand.product_id)
            locked_total_cost += cand.effective_price

        # Identify multi-slot stores when single_store_preferred is requested
        preferred_store_ids: set[int] = {c.store_id for c in locked_slot_assignments.values()}
        if request.single_store_preferred:
            store_slot_hits: dict[int, set[str]] = {}
            for slot in slots:
                for cand in eligible_candidates:
                    if self._slot_relevance(slot, cand, all_query_terms) > 0:
                        store_slot_hits.setdefault(cand.store_id, set()).add(slot.slot_key)
            for sid, hit_slots in store_slot_hits.items():
                if len(hit_slots) >= 2:
                    preferred_store_ids.add(sid)

        visually_matched_set = set(request.visually_matched_product_ids)
        slot_pools: list[tuple[SlotDefinition, list[tuple[PlannerCandidate, float, str, str]]]] = []
        for slot in slots:
            if slot.slot_key in locked_slot_assignments:
                locked_cand = locked_slot_assignments[slot.slot_key]
                geo_priority = self._classify_geo_priority(locked_cand, request.target_location)
                is_visual = locked_cand.product_id in visually_matched_set
                relevance = max(0.75, self._slot_relevance(slot, locked_cand, all_query_terms))
                score, reason = self._score_candidate(
                    slot=slot,
                    candidate=locked_cand,
                    relevance=relevance,
                    geo_priority=geo_priority,
                    target_location=request.target_location,
                    budget=request.budget,
                    slot_count=len(slots),
                    price_mode=request.price_mode,
                    visually_matched=is_visual,
                    guest_count=request.guest_count,
                )
                slot_pools.append((slot, [(locked_cand, score, geo_priority, f"مثبّت بناءً على طلبك، {reason}")]))
                continue

            scored_list: list[tuple[PlannerCandidate, float, str, str]] = []
            for candidate in eligible_candidates:
                if candidate.product_id in locked_product_id_set:
                    continue
                is_visual = candidate.product_id in visually_matched_set
                relevance = self._slot_relevance(slot, candidate, all_query_terms)
                if relevance <= 0.0:
                    continue
                if is_visual:
                    relevance = min(1.0, relevance + 0.15)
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
                    price_mode=request.price_mode,
                    visually_matched=is_visual,
                    guest_count=request.guest_count,
                )
                scored_list.append((candidate, score, geo_priority, reason))

            if request.price_mode == "cheaper":
                scored_list.sort(
                    key=lambda entry: (
                        -float(entry[0].effective_price),
                        entry[1],
                        1 if entry[2] == "same_district" else 0,
                    ),
                    reverse=True,
                )
            else:
                scored_list.sort(
                    key=lambda entry: (
                        entry[1],
                        1 if entry[2] == "same_district" else (0.5 if entry[2] == "same_governorate" else 0),
                        1 if entry[0].has_active_offer else 0,
                        -float(entry[0].effective_price),
                    ),
                    reverse=True,
                )

            top_pool = scored_list[:5]
            seen_in_pool = {entry[0].product_id for entry in top_pool}
            if preferred_store_ids:
                same_store_extras = [
                    entry
                    for entry in scored_list
                    if entry[0].store_id in preferred_store_ids
                    and entry[0].product_id not in seen_in_pool
                ][:2]
                top_pool.extend(same_store_extras)
                seen_in_pool.update(entry[0].product_id for entry in same_store_extras)

            cheapest_extra = [
                entry
                for entry in sorted(
                    scored_list,
                    key=lambda entry: (entry[0].effective_price, -entry[1]),
                )
                if entry[0].product_id not in seen_in_pool
            ][:2]
            slot_pools.append((slot, (top_pool + cheapest_extra)[:DEFAULT_TOP_K_PER_SLOT]))

        # Always select nearest available alternatives across slots when no exact catalog match exists
        nearest_match_used = False
        if all(not pool for _, pool in slot_pools) and eligible_candidates and slots:
            nearest_match_used = True
            fallback_pool: list[tuple[PlannerCandidate, float, str, str]] = []
            for candidate in eligible_candidates:
                is_visual = candidate.product_id in visually_matched_set
                geo_priority = self._classify_geo_priority(candidate, request.target_location)
                cand_text = normalize_arabic(
                    f"{candidate.name} {candidate.description} {candidate.category_name}"
                )
                partial_hits = sum(1 for tok in all_query_terms if tok and tok in cand_text)
                loose_rel = min(0.55, 0.25 + 0.08 * partial_hits)
                if is_visual:
                    loose_rel = max(loose_rel, 0.55)
                score, reason = self._score_candidate(
                    slot=slots[0],
                    candidate=candidate,
                    relevance=loose_rel,
                    geo_priority=geo_priority,
                    target_location=request.target_location,
                    budget=request.budget,
                    slot_count=len(slots),
                    price_mode=request.price_mode,
                    visually_matched=is_visual,
                    guest_count=request.guest_count,
                )
                fallback_pool.append(
                    (
                        candidate,
                        score,
                        geo_priority,
                        f"أقرب خيار متوفر في الكتالوج، {reason}",
                    )
                )
            fallback_pool.sort(
                key=lambda entry: (entry[1], -float(entry[0].effective_price)),
                reverse=True,
            )
            # Distribute closest distinct-category options across slots cleanly
            slot_count_to_fill = min(len(slot_pools), max(1, min(3, len(fallback_pool))))
            used_for_nearest: set[int] = set()
            for slot_idx in range(slot_count_to_fill):
                slot_def = slot_pools[slot_idx][0]
                slot_specific = [
                    entry for entry in fallback_pool if entry[0].product_id not in used_for_nearest
                ]
                if not slot_specific:
                    slot_specific = fallback_pool
                else:
                    used_for_nearest.add(slot_specific[0][0].product_id)
                slot_pools[slot_idx] = (slot_def, slot_specific[:DEFAULT_TOP_K_PER_SLOT])

        selected_by_slot = self._optimize_bundle(
            slot_pools=slot_pools,
            budget=request.budget,
            locked_slot_keys=set(locked_slot_assignments.keys()),
            single_store_preferred=request.single_store_preferred,
            price_mode=request.price_mode,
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

        for slot, _ in slot_pools:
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

        closest_over_budget: PlannerCandidate | None = None
        if not selected_items:
            same_curr_in_stock = [
                cand
                for cand in request.candidates
                if cand.currency == request.currency
                and cand.quantity > 0
                and cand.product_id not in excluded_set
            ]
            if same_curr_in_stock:
                matching_over = [
                    cand
                    for cand in same_curr_in_stock
                    if any(
                        self._slot_relevance(s, cand, all_query_terms) > 0
                        for s in slots
                    )
                ]
                pool_for_hint = matching_over or same_curr_in_stock
                closest_over_budget = min(
                    pool_for_hint,
                    key=lambda c: (c.effective_price, c.product_id),
                )

        requested_label = (request.message or request.occasion or "طلبك").strip()[:80]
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
            welcome_note=welcome_note,
            guest_count=request.guest_count,
            nearest_match_used=nearest_match_used,
            requested_label=requested_label,
            closest_over_budget=closest_over_budget,
        )

        return CoordinatorPlanResponse(
            occasion=resolved_occasion,
            summary=summary,
            selected_items=selected_items,
            unfilled_slots=unfilled_slots,
            planning_mode=planning_mode,
            nearest_match_used=nearest_match_used,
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
    def _sanitize_welcome_summary(note: str) -> str:
        """التحقق من سلامة الملخص الترحيبي القادم من Gemini ومنع أي اختلاق أرقام أو أسعار أو تسريب."""
        cleaned = (note or "").strip()
        if not cleaned or len(cleaned) > 350:
            return ""
        lowered = cleaned.lower()
        if any(marker in lowered for marker in UNSAFE_SUMMARY_MARKERS):
            return ""
        if re.search(r"[\d٠-٩]", cleaned):
            return ""
        if re.search(r"(?:ريال|\bsar\b|\byer\b|ر\.س|ر\.ي|\$|٪|%)", lowered):
            return ""
        return cleaned

    @staticmethod
    def _build_slots_from_gemini(intent: GeminiPlannerIntent) -> list[SlotDefinition]:
        """تحويل خانات Gemini إلى SlotDefinition مع إثراء الكلمات المفتاحية عند تطابقها مع الكتالوج."""
        built: list[SlotDefinition] = []
        seen_keys: set[str] = set()

        for index, raw_slot in enumerate(intent.slots[:4], start=1):
            slot_key = _sanitize_slot_key(raw_slot.slot_key, index)
            if slot_key in seen_keys:
                slot_key = f"{slot_key}_{index}"
            seen_keys.add(slot_key)

            catalog_match = SLOT_CATALOG.get(slot_key)
            raw_keywords = [
                normalize_arabic(kw)
                for kw in raw_slot.keywords
                if normalize_arabic(kw)
            ]
            label_tokens = [
                tok
                for tok in _tokenize_arabic(raw_slot.slot_label)
                if tok not in NON_PRODUCT_STOPWORDS
            ]
            merged_keywords = list(
                dict.fromkeys(
                    raw_keywords
                    + label_tokens
                    + (list(catalog_match.keywords) if catalog_match else [])
                )
            )
            raw_hints = [
                normalize_arabic(hint)
                for hint in raw_slot.category_hints
                if normalize_arabic(hint)
            ]
            merged_hints = list(
                dict.fromkeys(
                    raw_hints
                    + (list(catalog_match.category_hints) if catalog_match else [])
                )
            )

            built.append(
                SlotDefinition(
                    slot_key=slot_key,
                    slot_label=raw_slot.slot_label.strip(),
                    keywords=tuple(merged_keywords),
                    category_hints=tuple(merged_hints),
                    is_custom=catalog_match is None,
                )
            )

        return built

    @staticmethod
    def _resolve_occasion(
        occasion: str,
        message: str,
        llm_intent: GeminiPlannerIntent | None = None,
    ) -> str:
        if occasion:
            return occasion
        if llm_intent is not None and llm_intent.occasion_title.strip():
            return llm_intent.occasion_title.strip()
        norm_msg = normalize_arabic(message)
        for keys, _ in OCCASION_SLOTS:
            for key in keys:
                if key in norm_msg:
                    return key
        return "طلب مخصص"

    @classmethod
    def _split_specific_clauses(cls, message: str, preferences: list[str]) -> list[str]:
        """استخراج العبارات المنفصلة لطلبات العناصر المحددة مثل «قهوة ومكسرات» أو «ورق عنب وقهوة»."""
        raw_sources = [message, *preferences]
        clauses: list[str] = []
        for src in raw_sources:
            norm = normalize_arabic(src)
            if not norm:
                continue
            # Split on punctuation or standalone conjunctions or ' و<word>'
            parts = re.split(r"(?:[،,;+\n]+|\s+(?:مع|او)\s+|\s+و(?=\S{3,}))", norm)
            for part in parts:
                tokens = [
                    tok
                    for tok in _tokenize_arabic(part)
                    if tok not in NON_PRODUCT_STOPWORDS and len(tok) >= 2
                ]
                if tokens:
                    phrase = " ".join(dict.fromkeys(tokens))
                    if phrase not in clauses:
                        clauses.append(phrase)
        return clauses[:4]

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
        is_occasion_or_bundle = any(
            trigger in combined_text
            for triggers, _ in OCCASION_SLOTS
            for trigger in triggers
        ) or any(marker in combined_text for marker in BUNDLE_INTENT_MARKERS)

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
            if matched_keys:
                selected_keys = matched_keys[:4]
            elif is_occasion_or_bundle:
                selected_keys = list(DEFAULT_GIFT_SLOTS)

        # Ensure any explicit user slot keyword not already included is prioritized
        for key, slot in SLOT_CATALOG.items():
            if key not in selected_keys and any(kw in combined_text for kw in slot.keywords):
                if len(selected_keys) < 4:
                    selected_keys.append(key)
                else:
                    selected_keys[-1] = key

        ordered: list[SlotDefinition] = [SLOT_CATALOG[key] for key in selected_keys]

        # When user requests specific product(s)/category (e.g. "فستان كروشيه", "قهوة ومكسرات")
        specific_clauses = cls._split_specific_clauses(message, preferences)
        if not is_occasion_or_bundle:
            if specific_clauses:
                custom_slots: list[SlotDefinition] = list(ordered)
                for idx, clause in enumerate(specific_clauses, start=1):
                    clause_tokens = tuple(
                        dict.fromkeys(
                            tok
                            for tok in _tokenize_arabic(clause)
                            if tok not in NON_PRODUCT_STOPWORDS
                        )
                    )
                    already_covered = any(
                        any(
                            tok in slot.keywords or any(tok in kw for kw in slot.keywords)
                            for tok in clause_tokens
                        )
                        for slot in custom_slots
                    )
                    if already_covered:
                        continue
                    matched_cat_hints = tuple(
                        normalize_arabic(cat.name)
                        for cat in active_categories
                        if any(tok in normalize_arabic(cat.name) for tok in clause_tokens)
                    )
                    custom_slots.append(
                        SlotDefinition(
                            slot_key=f"custom_item_{idx}",
                            slot_label=clause,
                            keywords=clause_tokens,
                            category_hints=matched_cat_hints,
                            is_custom=True,
                        )
                    )
                if custom_slots:
                    return custom_slots[:4]

            if ordered:
                return ordered[:4]

        # For multi-slot occasion bundles, sort by category alignment and pad only if needed
        cat_names_norm = " ".join(
            normalize_arabic(cat.name) for cat in active_categories
        )
        candidate_cats_norm = " ".join(
            normalize_arabic(c.category_name + " " + c.name) for c in candidates
        )
        available_space = f"{cat_names_norm} {candidate_cats_norm}".strip()

        if available_space and ordered:
            ordered.sort(
                key=lambda s: any(
                    hint in available_space
                    for hint in (*s.category_hints, *s.keywords[:4])
                ),
                reverse=True,
            )

        if is_occasion_or_bundle and len(ordered) < 2:
            existing_keys = {s.slot_key for s in ordered}
            for fallback_key in DEFAULT_GIFT_SLOTS:
                if fallback_key not in existing_keys:
                    ordered.append(SLOT_CATALOG[fallback_key])
                    existing_keys.add(fallback_key)
                if len(ordered) >= 2:
                    break

        if not ordered:
            return [SLOT_CATALOG[k] for k in DEFAULT_GIFT_SLOTS[:2]]

        return ordered[:4]

    @staticmethod
    def _extract_query_terms(
        occasion: str,
        message: str,
        preferences: list[str],
        extra_terms: list[str] | None = None,
    ) -> set[str]:
        parts = [occasion, message, *preferences, *(extra_terms or ())]
        tokens: set[str] = set()
        for part in parts:
            for tok in _tokenize_arabic(part):
                if tok not in NON_PRODUCT_STOPWORDS:
                    tokens.add(tok)
                    for syn in _SYNONYM_LOOKUP.get(tok, ()):
                        if syn not in NON_PRODUCT_STOPWORDS:
                            tokens.add(syn)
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
        text_tokens = _tokenize_arabic(text)
        cat_norm = normalize_arabic(candidate.category_name)
        cat_tokens = _tokenize_arabic(cat_norm)

        slot_hits = 0
        fuzzy_slot_hits = 0
        for kw in slot.keywords:
            kw_norm = normalize_arabic(kw)
            if not kw_norm:
                continue
            if kw_norm in text or kw_norm in text_tokens:
                slot_hits += 1
            elif _fuzzy_token_match(kw_norm, text_tokens):
                fuzzy_slot_hits += 1

        cat_hits = 0
        for hint in slot.category_hints:
            hint_norm = normalize_arabic(hint)
            if hint_norm and (hint_norm in cat_norm or hint_norm in cat_tokens):
                cat_hits += 1

        # Isolate custom user-requested item slots so sibling-slot query terms don't bleed in.
        scoped_query_terms: set[str] = set() if slot.is_custom else query_terms
        pref_hits = 0
        fuzzy_pref_hits = 0
        for term in scoped_query_terms:
            if term in text or term in text_tokens:
                pref_hits += 1
            elif _fuzzy_token_match(term, text_tokens):
                fuzzy_pref_hits += 1

        if (
            slot_hits == 0
            and fuzzy_slot_hits == 0
            and cat_hits == 0
            and pref_hits == 0
            and fuzzy_pref_hits == 0
        ):
            return 0.0

        # Prioritize explicit slot/category matches when available, while never dropping
        # genuine user-query or fuzzy matches outside the static SLOT_CATALOG.
        if slot_hits > 0 or cat_hits > 0 or fuzzy_slot_hits > 0:
            score = min(
                1.0,
                0.35
                + 0.18 * slot_hits
                + 0.10 * fuzzy_slot_hits
                + 0.22 * cat_hits
                + 0.12 * pref_hits
                + 0.06 * fuzzy_pref_hits,
            )
            return score

        return min(
            0.92,
            0.30 + 0.16 * pref_hits + 0.12 * fuzzy_pref_hits,
        )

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
        price_mode: str = "balanced",
        visually_matched: bool = False,
        guest_count: int | None = None,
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
        visual_score = 0.24 if visually_matched else 0.0
        stock_score = (
            0.05
            if (guest_count is not None and guest_count > 1 and candidate.quantity >= guest_count)
            else 0.0
        )

        budget_fit = 0.0
        if budget > 0:
            fair_share = budget / max(1, slot_count)
            price_ratio = float(candidate.effective_price / budget)
            if price_mode == "cheaper":
                budget_fit = max(0.0, 0.14 * (1.0 - min(1.0, price_ratio)))
            elif price_mode == "premium":
                if candidate.effective_price <= budget:
                    budget_fit = 0.04 + 0.08 * min(1.0, price_ratio)
            else:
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
                + visual_score
                + stock_score
                + budget_fit,
            ),
        )

        reasons: list[str] = []
        if swap_mode and same_category:
            reasons.append("بديل من نفس التصنيف ضمن الميزانية المتبقية")
        elif swap_mode:
            reasons.append("بديل متاح ضمن الميزانية المتبقية")

        if visually_matched:
            reasons.append("تشابه بصري مع صورة الإلهام")
        if guest_count is not None and guest_count > 1 and candidate.quantity >= guest_count:
            reasons.append("كمية متوفرة تغطي عدد الضيوف")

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
    def _inter_store_proximity_bonus(
        picked: dict[str, tuple[PlannerCandidate, float, str, str]],
        used_stores: set[int],
    ) -> float:
        """مكافأة التكتل الجغرافي وتقليل المسافة البينية بين المتاجر المختارة لتقليل تكلفة التوصيل."""
        entries = list(picked.values())
        count = len(entries)
        if count <= 1:
            return 0.0

        same_store_consolidation = 0.025 * (count - len(used_stores))
        pair_proximities: list[float] = []

        for idx in range(count):
            cand_a = entries[idx][0]
            for jdx in range(idx + 1, count):
                cand_b = entries[jdx][0]
                if cand_a.store_id == cand_b.store_id:
                    pair_proximities.append(1.0)
                    continue

                dist_km = _haversine_km(
                    cand_a.store_latitude,
                    cand_a.store_longitude,
                    cand_b.store_latitude,
                    cand_b.store_longitude,
                )
                if dist_km is not None:
                    pair_proximities.append(math.exp(-dist_km / 5.0))
                elif (
                    cand_a.store_district_id is not None
                    and cand_a.store_district_id == cand_b.store_district_id
                ):
                    pair_proximities.append(0.75)
                elif (
                    cand_a.store_governorate_id is not None
                    and cand_a.store_governorate_id == cand_b.store_governorate_id
                ):
                    pair_proximities.append(0.35)
                else:
                    pair_proximities.append(0.0)

        avg_proximity = sum(pair_proximities) / max(1, len(pair_proximities))
        return same_store_consolidation + (0.06 * avg_proximity)

    @classmethod
    def _optimize_bundle(
        cls,
        slot_pools: list[tuple[SlotDefinition, list[tuple[PlannerCandidate, float, str, str]]]],
        budget: Decimal,
        *,
        locked_slot_keys: set[str] | None = None,
        single_store_preferred: bool = False,
        price_mode: str = "balanced",
    ) -> dict[str, tuple[PlannerCandidate, float, str, str]]:
        """اختيار أفضل توليفة من العناصر لا تتجاوز الميزانية وتوازن بين العدد والتنوع والتكتل الجغرافي."""
        locked_keys = locked_slot_keys or set()
        options_per_slot: list[list[tuple[str, tuple[PlannerCandidate, float, str, str] | None]]] = []
        for slot, pool in slot_pools:
            choices: list[tuple[str, tuple[PlannerCandidate, float, str, str] | None]] = [
                (slot.slot_key, item) for item in pool
            ]
            if slot.slot_key not in locked_keys or not pool:
                choices.append((slot.slot_key, None))
            options_per_slot.append(choices)

        best_key: tuple | None = None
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
            geo_cluster_bonus = cls._inter_store_proximity_bonus(picked, used_stores)
            store_consolidation_rank = (
                -len(used_stores) if single_store_preferred and filled_count > 1 else 0
            )
            cost_rank = (
                total_cost
                if price_mode == "premium"
                else -total_cost
            )
            mode_bonus = 0.0
            if budget > 0 and filled_count > 0:
                if price_mode == "cheaper":
                    mode_bonus = 0.12 * (1.0 - min(1.0, float(total_cost / budget)))
                elif price_mode == "premium":
                    mode_bonus = 0.12 * min(1.0, float(total_cost / budget))

            candidate_key = (
                filled_count,
                store_consolidation_rank,
                distinct_categories,
                round(score_sum + geo_cluster_bonus + mode_bonus, 6),
                cost_rank,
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
            diff = cheapest - remaining_budget
            return (
                f"أقل سعر متاح لعنصر «{slot.slot_label}» هو {cheapest} {currency}، "
                f"وينقص عن المتبقي من الميزانية ({remaining_budget} {currency}) بمقدار {diff} {currency} فقط."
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
        welcome_note: str = "",
        guest_count: int | None = None,
        nearest_match_used: bool = False,
        requested_label: str = "",
        closest_over_budget: PlannerCandidate | None = None,
    ) -> str:
        if not selected_items:
            if closest_over_budget is not None:
                diff = max(Decimal("0"), closest_over_budget.effective_price - budget)
                return (
                    f"لا تتوفر حاليًا منتجات مطابقة تمامًا لـ «{requested_label or occasion}» "
                    f"ضمن ميزانية {budget} {currency}، ولكن أقرب منتج متوفر مناسب هو "
                    f"«{closest_over_budget.name}» بسعر {closest_over_budget.effective_price} {currency} "
                    f"(بفارق {diff} {currency} فقط فوق الميزانية)."
                )
            return (
                f"لا تتوفر حاليًا منتجات مطابقة تمامًا لـ «{requested_label or occasion}» "
                f"ضمن ميزانية {budget} {currency} في الكتالوج."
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
        if guest_count is not None and guest_count > 1:
            parts.append(f"مع مراعاة عدد الضيوف ({guest_count} شخصًا)")
        if same_district_count:
            parts.append(f"مع أولوية القرب الجغرافي ({same_district_count} في نفس المديرية)")
        if offers_count:
            parts.append(f"والاستفادة من {offers_count} عروض نشطة (توفير {savings} {currency})")
        if unfilled_slots:
            parts.append(f"وتبقّى {len(unfilled_slots)} عناصر غير مغطاة ضمن الميزانية")

        factual_summary = "، ".join(parts) + "."
        if nearest_match_used:
            label = requested_label or occasion
            factual_summary = (
                f"لا تتوفر حاليًا منتجات مطابقة تمامًا لـ «{label}»، ولكن هذه أقرب المنتجات "
                f"المتوفرة المناسبة لطلبك: {factual_summary}"
            )
        if guest_count is not None and guest_count > 1:
            low_stock_items = [c for c in selected_candidates if c.quantity < guest_count]
            if low_stock_items:
                factual_summary += (
                    f" ملاحظة توفر الكمية: بعض المنتجات المختارة تتوفر بكمية أقل من {guest_count} "
                    "وحدة، يُرجى التأكد من حجم التقديم أو التواصل مع الأسرة عند الطلب."
                )
        if welcome_note and not nearest_match_used:
            return f"{welcome_note} {factual_summary}"
        return factual_summary


_planner_service = HybridPlannerService()


def get_planner_service() -> HybridPlannerService:
    """إرجاع خدمة تخطيط باقات المناسبات المشتركة."""
    return _planner_service
