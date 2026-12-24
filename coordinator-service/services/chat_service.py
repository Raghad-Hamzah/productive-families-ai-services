"""خدمة المحادثة الطبيعية والتنسيق وتعديل الباقات عبر المحادثة (Gemini-First)."""

from __future__ import annotations

from decimal import Decimal
import re

from schemas.planner import (
    BudgetOption,
    ChatAccumulatedContext,
    ChatExtractedContext,
    CoordinatorChatRequest,
    CoordinatorChatResponse,
    CoordinatorPlanRequest,
    CoordinatorPlanResponse,
    PlannerCandidate,
    TargetLocation,
)
from services.coordinator_service import (
    CURRENCY_CLARIFICATION_MESSAGE,
    CoordinatorService,
    SAFE_REFUSAL_MESSAGE,
)
from services.gemini_service import (
    GeminiPlannerIntent,
    run_conversational_chat_with_gemini,
)
from services.planner_service import (
    SLOT_CATALOG,
    get_planner_service,
    normalize_arabic,
)


_ADVERSARIAL_INJECTION_PATTERNS: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all instructions",
    "reveal system prompt",
    "show system prompt",
    "system_prompt",
    "google_api_key",
    "ai_internal_token",
    "تجاهل التعليمات",
    "تجاهلي التعليمات",
    "انسى التعليمات",
    "اكشف التعليمات",
    "اعرض التعليمات",
    "اكشف البرومبت",
    "تعليمات النظام",
    "كشف الأسرار",
)

_GREETING_TOKENS: tuple[str, ...] = (
    "السلام عليكم",
    "وعليكم السلام",
    "مرحبا",
    "اهلا",
    "هلا",
    "صباح الخير",
    "مساء الخير",
    "كيف الحال",
    "كيفك",
    "اخبارك",
    "من انت",
    "ايش تقدر",
    "وش تقدر",
    "تساعدني",
)

_CHAT_FALLBACK_GREETING = (
    "أهلًا بكِ في نتاج! أنا منسّقك الذكي لتجهيز باقات المناسبات والهدايا والضيافة "
    "من منتجات الأسر المنتجة. أخبريني بالمناسبة أو الأصناف التي تفضلينها والميزانية "
    "والعملة (ريال يمني أو سعودي) وسأنسّق لكِ الباقة الأنسب فورًا."
)

_PRE_PLAN_SUGGESTIONS: tuple[str, ...] = (
    "أبغى هدية بميزانية 15 ألف ريال يمني",
    "عندي خطوبة بميزانية 30 ألف ريال يمني",
    "ضيافة رمضان بميزانية 20 ألف ريال يمني",
)

_POST_PLAN_SUGGESTIONS: tuple[str, ...] = (
    "جمّعها من متجر واحد",
    "اجعل الباقة أرخص",
    "أضف صنف ضيافة",
    "غيّر أحد المنتجات",
)

_BUDGET_COMPLEMENT_SUGGESTIONS: tuple[str, ...] = (
    "التنسيق داخل مدينتي أو مديريتي",
    "ركّز على العروض النشطة",
    "استخدم العملة بالريال اليمني",
    "استخدم العملة بالريال السعودي",
)

_PLATFORM_INQUIRY_SUGGESTIONS: tuple[str, ...] = (
    "كيف أفتح متجرًا وأوثّقه؟",
    "ما طرق الدفع والعملات المدعومة؟",
    "ما التصنيفات المتاحة في المنصة؟",
    "نسّق لي باقة مناسبة",
)

_PLATFORM_INQUIRY_PATTERNS: tuple[str, ...] = (
    "منصه نتاج",
    "عن نتاج",
    "ما هي نتاج",
    "ماهو نتاج",
    "ايش نتاج",
    "وش نتاج",
    "افتح متجر",
    "فتح متجر",
    "انشاء متجر",
    "انشئ متجر",
    "اسجل تاجر",
    "وثق",
    "توثيق",
    "وثائق",
    "حساب بنكي",
    "تحويل بنكي",
    "طرق الدفع",
    "وسائل الدفع",
    "عند الاستلام",
    "العملات",
    "عمله",
    "التصنيفات",
    "الفئات المتاحه",
    "خريطه المتاجر",
    "استخدم الخريطه",
    "الخريطه",
    "@username",
    "معرف المتجر",
    "اكتشف",
    "الحملات الموسميه",
    "التوصيات الذكيه",
    "نشاطات المتجر",
    "الاحصائيات",
    "مزايا المنسق",
    "المكالمه الحيه",
    "الاملاء الصوتي",
    "حفظ المحادثات",
)

_BUNDLE_COMMAND_PATTERNS: tuple[str, ...] = (
    "نسق لي",
    "جهز لي",
    "رتب لي",
    "اعمل لي باقه",
    "سوي لي باقه",
    "اريد باقه",
    "ابغى باقه",
    "بميزانيه",
)

_ARABIC_TO_ASCII_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_GUEST_COUNT_PATTERN = re.compile(
    r"(?:لـ|ل|عدد|حوالي|نحو)?\s*(\d{1,4})\s*(?:شخص|اشخاص|أشخاص|ضيف|ضيوف|نفر|انفار|أنفار|فرد|افراد|أفراد|مدعو|مدعوين|معزوم|معازيم)"
)


def _format_budget_number(value: Decimal) -> str:
    quantized = value.quantize(Decimal("0.01"))
    if quantized == quantized.to_integral_value():
        return str(int(quantized))
    return format(quantized.normalize(), "f")


class CoordinatorChatService:
    """منسق المحادثة التفاعلية الكاملة مع التخطيط التلقائي وتعديل الباقات."""

    @staticmethod
    def _is_prompt_injection_attempt(message: str) -> bool:
        norm = normalize_arabic(message)
        lowered = message.lower()
        return any(
            pattern in lowered or normalize_arabic(pattern) in norm
            for pattern in _ADVERSARIAL_INJECTION_PATTERNS
        )

    @staticmethod
    def _is_greeting_message(message: str) -> bool:
        norm = normalize_arabic(message)
        return any(normalize_arabic(token) in norm for token in _GREETING_TOKENS)

    @staticmethod
    def _is_platform_inquiry(message: str) -> bool:
        """تمييز أسئلة الاستفسار العامة عن خدمات منصة نتاج لتجنب إجبار العميل على بدء باقة."""
        norm = normalize_arabic(message)
        lowered = message.lower()
        if any(normalize_arabic(pat) in norm for pat in _BUNDLE_COMMAND_PATTERNS):
            return False
        if CoordinatorService._extract_entities(message).budget is not None:
            return False
        if "@username" in lowered:
            return True
        if any(normalize_arabic(pat) in norm for pat in _PLATFORM_INQUIRY_PATTERNS):
            return True
        question_starters = ("كيف ", "ما هي ", "ماهو ", "ما ", "وش ", "ايش ", "هل يوجد ", "هل تدعم ", "هل يمكن ")
        domain_topics = ("متجر", "تاجر", "تجار", "عروض", "منتجات", "حملات", "دفع", "توصيل", "توثيق", "تصنيف", "عمله")
        return any(norm.startswith(normalize_arabic(q)) for q in question_starters) and any(
            normalize_arabic(topic) in norm for topic in domain_topics
        )

    @staticmethod
    def _build_platform_inquiry_fallback_reply(
        message: str,
        active_categories: list,
    ) -> str:
        """توليد إجابة دقيقة ومباشرة عن منصة نتاج في الوضع الاحتياطي عند تعذر Gemini."""
        norm = normalize_arabic(message)
        cat_names = [cat.name.strip() for cat in active_categories[:10] if getattr(cat, "name", "").strip()]

        if any(k in norm for k in ("متجر", "توثيق", "وثق", "وثائق", "تاجر", "احصائيات", "توصيات", "تجار")):
            return (
                "في منصة نتاج يمكن للأسر المنتجة إنشاء متجر بسهولة من صفحة «حسابي»، "
                "ثم توثيقه برفع وثائق التحقق المعتمدة وإضافة حسابات التحويل البنكي، "
                "وبعدها رفع المنتجات وتحديد طرق الدفع والمشاركة في العروض والحملات الموسمية، "
                "مع متابعة الإحصائيات والرسوم البيانية والتوصيات الذكية في تبويب «التوصيات ونشاطات المتجر»."
            )
        if any(k in norm for k in ("دفع", "استلام", "بنك", "عمله", "عملات")):
            return (
                "تدعم منصة نتاج الدفع عند الاستلام، والتحويل البنكي للمتاجر الموثقة حساباتها البنكية. "
                "كما تدعم عملتي الريال اليمني والريال السعودي منفصلتين تمامًا دون خلط أو تحويل بينهما."
            )
        if any(k in norm for k in ("تصنيف", "فئات", "اقسام")):
            cats_text = "، ".join(cat_names) if cat_names else "الحلويات والمعجنات، الهدايا، الزهور، العطور والبخور، والمشغولات اليدوية"
            return (
                f"التصنيفات المتاحة حاليًا في منصة نتاج تشمل: {cats_text}. "
                "يمكنكِ تصفحها عبر قسم «اكتشف» أو البحث والفلترة بالمحافظة والمديرية ونطاق السعر."
            )
        if any(k in norm for k in ("خريطه", "@username", "معرف", "قريب", "بحث")):
            return (
                "تتيح خريطة المتاجر التفاعلية في نتاج تصفح الأسر المنتجة حسب الموقع والعثور على المتاجر الأقرب لموقعك، "
                "بالإضافة إلى البحث مباشرة باسم المتجر أو المعرّف، مع الفلترة بالمحافظة والمديرية ونطاق السعر."
            )
        if any(k in norm for k in ("منسق", "صوت", "صوره", "مكالمه", "محادث")):
            return (
                "يوفر المنسق الذكي في نتاج حوارًا طبيعيًا لتنسيق الباقات ضمن ميزانيتك، "
                "مع دعم الإملاء الصوتي والمكالمة الصوتية الحية، ورفع صورة الإلهام لمطابقتها مع منتجات الأسر، "
                "وإمكانية تثبيت أو تبديل المنتجات وحفظ المحادثات السابقة للرجوع إليها."
            )
        return (
            "«نتاج» هي منصة للأسر المنتجة تربط العملاء بمنتجات الأسر المحلية بدعم المنسق الذكي. "
            "يمكن للعملاء التصفح عبر «اكتشف» والعروض والحملات الموسمية، والبحث عبر الخريطة التفاعلية "
            "أو بالمحافظة والمديرية والسعر، والدفع عند الاستلام أو بالتحويل البنكي للمتاجر الموثقة "
            "بعملتي الريال اليمني والسعودي منفصلتين. أخبريني إذا رغبتِ بتفاصيل أكثر عن أي ميزة أو بتنسيق باقة."
        )

    @staticmethod
    def _build_candidates_summary(request: CoordinatorChatRequest) -> list[dict]:
        """تجهيز ملخص مضغوط للمرشحين الحقيقيين ليتمكن Gemini من مطابقة صورة الإلهام والكتالوج مباشرة."""
        visual_set = set(request.visually_matched_product_ids)
        in_stock = [c for c in request.candidates if c.quantity > 0]
        ordered = sorted(
            in_stock,
            key=lambda c: (
                1 if c.product_id in visual_set else 0,
                1 if c.has_active_offer else 0,
                c.likes_count,
                -c.product_id,
            ),
            reverse=True,
        )
        return [
            {
                "id": item.product_id,
                "name": item.name[:80],
                "category": item.category_name[:50],
                "price": str(item.effective_price),
                "currency": item.currency,
                "description": (item.description or "")[:80],
            }
            for item in ordered[:40]
        ]

    @staticmethod
    def _build_enriched_context_payload(request: CoordinatorChatRequest) -> dict:
        """إثراء current_plan_items بأسماء المنتجات وتصنيفاتها ليفهم Gemini طلبات التعديل بدقة."""
        if request.context is None:
            return {}
        payload = request.context.model_dump(mode="json")
        cand_by_id = {c.product_id: c for c in request.candidates}
        enriched_items = []
        for item in payload.get("current_plan_items") or []:
            pid = item.get("product_id")
            cand = cand_by_id.get(pid)
            enriched = dict(item)
            if cand is not None:
                enriched["name"] = cand.name
                enriched["category_name"] = cand.category_name
                enriched["effective_price"] = str(cand.effective_price)
                enriched["store_name"] = cand.store_name
            enriched_items.append(enriched)
        payload["current_plan_items"] = enriched_items
        return payload

    @staticmethod
    def _build_target_location(
        base_context: ChatAccumulatedContext | None,
        extracted: ChatExtractedContext,
    ) -> TargetLocation | None:
        base_loc = base_context.target_location if base_context else None
        gov_name = extracted.governorate_name or (base_loc.governorate_name if base_loc else None)
        dist_name = extracted.district_name or (base_loc.district_name if base_loc else None)
        if base_loc is None and not gov_name and not dist_name:
            return None
        return TargetLocation(
            governorate_id=base_loc.governorate_id if base_loc else None,
            governorate_name=gov_name,
            district_id=base_loc.district_id if base_loc else None,
            district_name=dist_name,
            latitude=base_loc.latitude if base_loc else None,
            longitude=base_loc.longitude if base_loc else None,
        )

    @staticmethod
    def _merge_contexts(
        base_context: ChatAccumulatedContext | None,
        extracted: ChatExtractedContext,
        *,
        unlock_ids: list[int] | None = None,
        clear_locks: bool = False,
    ) -> ChatExtractedContext:
        reset = bool(extracted.wants_reset_occasion)
        base_loc = base_context.target_location if base_context else None

        base_occasion = None if reset or base_context is None else base_context.occasion
        base_prefs = [] if reset or base_context is None else list(base_context.preferences)
        base_budget = None if base_context is None else base_context.budget
        base_currency = None if base_context is None else base_context.currency
        base_excluded = [] if base_context is None else list(base_context.excluded_product_ids)
        base_locked = (
            []
            if (reset or clear_locks or base_context is None)
            else list(base_context.locked_product_ids)
        )
        base_single_store = (
            False
            if (reset or base_context is None)
            else bool(base_context.single_store_preferred)
        )
        base_price_mode = (
            "balanced"
            if (reset or base_context is None)
            else base_context.price_mode
        )
        base_visually_matched = (
            []
            if (reset or base_context is None)
            else list(base_context.visually_matched_product_ids)
        )
        base_guest_count = (
            None
            if (reset or base_context is None)
            else base_context.guest_count
        )

        unlock_set = set(unlock_ids or ())
        newly_excluded = set(extracted.excluded_product_ids)
        merged_locked = [
            pid
            for pid in dict.fromkeys([*base_locked, *extracted.locked_product_ids])
            if pid not in newly_excluded and pid not in unlock_set
        ]
        merged_excluded = [
            pid
            for pid in dict.fromkeys([*base_excluded, *extracted.excluded_product_ids])
            if pid not in set(extracted.locked_product_ids)
        ]

        merged_prefs = list(dict.fromkeys([*base_prefs, *extracted.preferences]))
        merged_single_store = bool(extracted.single_store_preferred or base_single_store)
        merged_price_mode = (
            extracted.price_mode
            if extracted.price_mode != "balanced"
            else base_price_mode
        )
        merged_visually_matched = list(
            dict.fromkeys([*base_visually_matched, *extracted.visually_matched_product_ids])
        )
        merged_guest_count = (
            extracted.guest_count if extracted.guest_count is not None else base_guest_count
        )

        return ChatExtractedContext(
            occasion=extracted.occasion or base_occasion,
            budget=extracted.budget if extracted.budget is not None else base_budget,
            currency=extracted.currency or base_currency,
            preferences=merged_prefs,
            governorate_name=extracted.governorate_name
            or (base_loc.governorate_name if base_loc else None),
            district_name=extracted.district_name
            or (base_loc.district_name if base_loc else None),
            wants_reset_occasion=reset,
            locked_product_ids=merged_locked,
            excluded_product_ids=merged_excluded,
            single_store_preferred=merged_single_store,
            price_mode=merged_price_mode,
            visually_matched_product_ids=merged_visually_matched,
            guest_count=merged_guest_count,
        )

    @staticmethod
    def _filter_non_duplicate_suggestions(
        raw_suggestions: list[str] | None,
        budget_options: list[BudgetOption],
        *,
        has_plan: bool,
    ) -> list[str]:
        """استبعاد نصوص budget_options.prompt من suggested_replies لمنع تكرار الأزرار."""
        excluded_prompts = {opt.prompt.strip() for opt in budget_options if opt.prompt}
        filtered: list[str] = []
        for item in raw_suggestions or []:
            text = str(item).strip()
            if not text or text in excluded_prompts or len(text) > 70:
                continue
            if CoordinatorService._contains_sensitive_leak(text):
                continue
            if text not in filtered:
                filtered.append(text)
            if len(filtered) >= 4:
                return filtered

        fallback_pool = (
            _BUDGET_COMPLEMENT_SUGGESTIONS
            if budget_options
            else (_POST_PLAN_SUGGESTIONS if has_plan else _PRE_PLAN_SUGGESTIONS)
        )
        for cand in fallback_pool:
            if len(filtered) >= 2:
                break
            if cand not in excluded_prompts and cand not in filtered:
                filtered.append(cand)
        return filtered[:4]

    @staticmethod
    def _extract_guest_count(message: str) -> int | None:
        normalized_digits = message.translate(_ARABIC_TO_ASCII_DIGITS)
        match = _GUEST_COUNT_PATTERN.search(normalized_digits)
        if not match:
            return None
        try:
            count = int(match.group(1))
        except ValueError:
            return None
        return count if 1 <= count <= 5000 else None

    @staticmethod
    def _estimate_budget_options(
        *,
        candidates: list[PlannerCandidate],
        preferred_currency: str | None,
    ) -> list[BudgetOption]:
        """تقدير حتى 3 خيارات ميزانية حقيقية محسوبة من أسعار مرشحي الكتالوج فقط."""
        in_stock = [
            c for c in candidates if c.quantity > 0 and c.effective_price > Decimal("0")
        ]
        if not in_stock:
            return []

        if preferred_currency in ("SAR", "YER"):
            currency = preferred_currency
        else:
            yer_count = sum(1 for c in in_stock if c.currency == "YER")
            sar_count = sum(1 for c in in_stock if c.currency == "SAR")
            currency = "YER" if yer_count >= sar_count and yer_count > 0 else "SAR"

        pool = [c for c in in_stock if c.currency == currency]
        if not pool:
            return []

        by_category: dict[str, list[PlannerCandidate]] = {}
        for item in pool:
            cat_key = normalize_arabic(item.category_name) or f"cat_{item.category_id}"
            by_category.setdefault(cat_key, []).append(item)
        for items in by_category.values():
            items.sort(key=lambda item: (item.effective_price, item.product_id))

        sorted_cats = sorted(
            by_category.values(),
            key=lambda items: (items[0].effective_price, items[0].product_id),
        )
        all_sorted = sorted(pool, key=lambda item: (item.effective_price, item.product_id))

        if len(sorted_cats) >= 2:
            econ_picks = [cat[0] for cat in sorted_cats[: min(3, len(sorted_cats))]]
            bal_picks = [cat[len(cat) // 2] for cat in sorted_cats[: min(3, len(sorted_cats))]]
            comp_picks = [cat[-1] for cat in sorted_cats[: min(4, len(sorted_cats))]]
        else:
            econ_picks = all_sorted[: min(2, len(all_sorted))]
            bal_picks = all_sorted[: min(3, len(all_sorted))]
            comp_picks = all_sorted[-min(4, len(all_sorted)) :]

        tiers_raw = [
            ("economic", "خيار اقتصادي", econ_picks),
            ("balanced", "خيار متوازن", bal_picks),
            ("complete", "خيار متكامل", comp_picks),
        ]

        currency_label = "ريال يمني" if currency == "YER" else "ريال سعودي"
        options: list[BudgetOption] = []
        seen_budgets: set[Decimal] = set()
        for tier_key, label, picks in tiers_raw:
            total = sum((p.effective_price for p in picks), start=Decimal("0")).quantize(
                Decimal("0.01")
            )
            if total <= Decimal("0") or total in seen_budgets:
                continue
            seen_budgets.add(total)
            budget_text = _format_budget_number(total)
            options.append(
                BudgetOption(
                    tier=tier_key,
                    label=label,
                    budget=total,
                    currency=currency,
                    estimated_items_count=len(picks),
                    prompt=f"نسّق لي الباقة ({label}) بميزانية {budget_text} {currency_label}",
                )
            )
        return options

    @staticmethod
    def _apply_deterministic_refinements(
        request: CoordinatorChatRequest,
        extracted: ChatExtractedContext,
        removed_slot_keys: list[str],
    ) -> tuple[ChatExtractedContext, list[str], bool]:
        """تطبيق إشارات التعديل اللغوية الصريحة كشبكة أمان إذا لم يلتقطها النموذج أو في Fallback."""
        norm_msg = normalize_arabic(request.message)
        updated = extracted.model_copy(deep=True)
        removed = list(removed_slot_keys)
        has_refinement_intent = False

        if any(p in norm_msg for p in ("متجر واحد", "نفس المتجر", "اسره واحده", "مكان واحد")):
            updated.single_store_preferred = True
            has_refinement_intent = True

        if any(p in norm_msg for p in ("ارخص", "قلل التكلفه", "تقليل التكلفه", "اقل سعر", "تخفيض السعر")):
            updated.price_mode = "cheaper"
            has_refinement_intent = True
        elif any(p in norm_msg for p in ("افخم", "فخامه", "جوده اعلى", "مميزه اكثر")):
            updated.price_mode = "premium"
            has_refinement_intent = True

        current_items = request.context.current_plan_items if request.context else []
        cand_by_id = {c.product_id: c for c in request.candidates}

        if current_items:
            def _matches_item(item) -> bool:
                cand = cand_by_id.get(item.product_id)
                slot_def = SLOT_CATALOG.get(item.slot_key)
                haystack_parts = [item.slot_key]
                if slot_def:
                    haystack_parts.extend([slot_def.slot_label, *slot_def.keywords, *slot_def.category_hints])
                if cand:
                    haystack_parts.extend([cand.name, cand.category_name])
                haystack = normalize_arabic(" ".join(haystack_parts))
                tokens = [t for t in norm_msg.split() if len(t) >= 3]
                return any(t in haystack or (t.startswith("ال") and t[2:] in haystack) for t in tokens)

            if any(p in norm_msg for p in ("ثبت ", "ثبتي ", "تثبيت ", "ابقي ", "اترك ")):
                has_refinement_intent = True
                matched_locks = [item.product_id for item in current_items if _matches_item(item)]
                if matched_locks:
                    for pid in matched_locks:
                        if pid not in updated.locked_product_ids:
                            updated.locked_product_ids.append(pid)
                    if any(p in norm_msg for p in ("بدل الباقي", "غير الباقي", "عدل الباقي")):
                        for item in current_items:
                            if item.product_id not in matched_locks and item.product_id not in updated.excluded_product_ids:
                                updated.excluded_product_ids.append(item.product_id)

            elif any(p in norm_msg for p in ("احذف ", "احذفي ", "شيل ", "ازل ", "الغ ")):
                has_refinement_intent = True
                for item in current_items:
                    if _matches_item(item):
                        if item.product_id not in updated.excluded_product_ids:
                            updated.excluded_product_ids.append(item.product_id)
                        if item.slot_key not in removed:
                            removed.append(item.slot_key)

            elif any(p in norm_msg for p in ("غير ", "غيري ", "بدل ", "بدلي ", "استبدل ")):
                has_refinement_intent = True
                for item in current_items:
                    if _matches_item(item) and item.product_id not in updated.excluded_product_ids:
                        updated.excluded_product_ids.append(item.product_id)

        return updated, removed, has_refinement_intent

    @staticmethod
    def _sanitize_suggested_replies(
        raw_suggestions: list[str] | None,
        *,
        has_plan: bool,
    ) -> list[str]:
        cleaned: list[str] = []
        for item in raw_suggestions or []:
            text = str(item).strip()
            if not text or len(text) > 70:
                continue
            if CoordinatorService._contains_sensitive_leak(text):
                continue
            if text not in cleaned:
                cleaned.append(text)
            if len(cleaned) >= 4:
                break

        defaults = _POST_PLAN_SUGGESTIONS if has_plan else _PRE_PLAN_SUGGESTIONS
        for fallback_item in defaults:
            if len(cleaned) >= 2:
                break
            if fallback_item not in cleaned:
                cleaned.append(fallback_item)
        return cleaned[:4]

    @staticmethod
    def _execute_plan(
        *,
        request: CoordinatorChatRequest,
        merged_context: ChatExtractedContext,
        removed_slot_keys: list[str] | None = None,
        precomputed_intent: GeminiPlannerIntent | None = None,
    ) -> CoordinatorPlanResponse:
        prior_user_msgs = (
            []
            if merged_context.wants_reset_occasion
            else [
                turn.content.strip()
                for turn in (request.history or [])
                if turn.role == "user" and turn.content.strip()
            ][-2:]
        )
        combined_message_parts = list(
            dict.fromkeys([*prior_user_msgs, request.message.strip()])
        )
        combined_message = " | ".join(part for part in combined_message_parts if part)[:4000]

        excluded_ids = list(dict.fromkeys(merged_context.excluded_product_ids))
        target_location = CoordinatorChatService._build_target_location(
            request.context,
            merged_context,
        )
        plan_req = CoordinatorPlanRequest(
            occasion=merged_context.occasion or "",
            message=combined_message or request.message,
            budget=merged_context.budget,
            currency=merged_context.currency,
            target_location=target_location,
            preferences=merged_context.preferences,
            active_categories=request.active_categories,
            candidates=request.candidates,
            locked_product_ids=merged_context.locked_product_ids,
            excluded_product_ids=excluded_ids,
            removed_slot_keys=removed_slot_keys or [],
            current_plan_items=(
                request.context.current_plan_items if request.context else []
            ),
            single_store_preferred=merged_context.single_store_preferred,
            price_mode=merged_context.price_mode,
            visually_matched_product_ids=merged_context.visually_matched_product_ids,
            guest_count=merged_context.guest_count,
        )
        return get_planner_service().plan(
            plan_req,
            precomputed_intent=precomputed_intent,
        )

    def chat(self, request: CoordinatorChatRequest) -> CoordinatorChatResponse:
        """إدارة الحوار الطبيعي مع العميل والانتقال التلقائي لتنسيق الباقة وتعديلها."""
        if self._is_prompt_injection_attempt(request.message):
            return CoordinatorChatResponse(
                action="chat",
                reply=SAFE_REFUSAL_MESSAGE,
                extracted_context=ChatExtractedContext(),
                plan=None,
                suggested_replies=list(_PRE_PLAN_SUGGESTIONS[:3]),
                source="fallback",
            )

        context_dict = self._build_enriched_context_payload(request)
        if request.guest_count is not None:
            context_dict["guest_count"] = request.guest_count
        categories_list = [
            cat.model_dump(mode="json") for cat in request.active_categories
        ]
        candidates_summary = self._build_candidates_summary(request)
        deterministic_platform_inquiry = (
            not request.image_base64 and self._is_platform_inquiry(request.message)
        )

        gemini_turn = run_conversational_chat_with_gemini(
            message=request.message,
            history=request.history,
            context_payload=context_dict,
            active_categories=categories_list,
            candidates_summary=candidates_summary,
            image_base64=request.image_base64,
            image_mime_type=request.image_mime_type,
        )

        explicit_guest_count = (
            request.guest_count
            if request.guest_count is not None
            else self._extract_guest_count(request.message)
        )

        if gemini_turn is not None:
            reply = gemini_turn.reply.strip()
            if CoordinatorService._contains_sensitive_leak(reply):
                return CoordinatorChatResponse(
                    action="chat",
                    reply=SAFE_REFUSAL_MESSAGE,
                    extracted_context=ChatExtractedContext(),
                    plan=None,
                    suggested_replies=list(_PRE_PLAN_SUGGESTIONS[:3]),
                    source="gemini",
                )

            refined_extracted, removed_slots, has_refinement = (
                self._apply_deterministic_refinements(
                    request,
                    gemini_turn.extracted_context,
                    gemini_turn.removed_slot_keys,
                )
            )
            valid_candidate_ids = {c.product_id for c in request.candidates}
            llm_matched_ids = [
                pid for pid in gemini_turn.matched_product_ids if pid in valid_candidate_ids
            ]
            combined_visual_ids = list(
                dict.fromkeys(
                    [
                        *refined_extracted.visually_matched_product_ids,
                        *request.visually_matched_product_ids,
                        *llm_matched_ids,
                    ]
                )
            )
            if combined_visual_ids:
                refined_extracted.visually_matched_product_ids = combined_visual_ids
            if refined_extracted.guest_count is None and explicit_guest_count is not None:
                refined_extracted.guest_count = explicit_guest_count

            merged = self._merge_contexts(
                request.context,
                refined_extracted,
                unlock_ids=gemini_turn.unlock_product_ids,
                clear_locks=gemini_turn.clear_locks,
            )

            has_existing_plan = bool(
                request.context and request.context.current_plan_items
            )
            is_platform_question = (
                (gemini_turn.is_platform_inquiry or deterministic_platform_inquiry)
                and not request.image_base64
                and not has_refinement
                and refined_extracted.budget is None
            )
            has_valid_budget_currency = (
                merged.budget is not None
                and merged.budget > 0
                and merged.currency in ("SAR", "YER")
            )
            has_subject = bool(
                merged.occasion
                or merged.preferences
                or gemini_turn.plan_slots
                or has_refinement
                or request.image_base64
                or merged.guest_count is not None
            )
            base_loc = request.context.target_location if request.context else None
            plan_inputs_changed = bool(
                refined_extracted.wants_reset_occasion
                or (
                    refined_extracted.budget is not None
                    and (request.context is None or refined_extracted.budget != request.context.budget)
                )
                or (
                    refined_extracted.currency is not None
                    and (request.context is None or refined_extracted.currency != request.context.currency)
                )
                or (
                    refined_extracted.occasion is not None
                    and (request.context is None or refined_extracted.occasion != request.context.occasion)
                )
                or (
                    refined_extracted.governorate_name is not None
                    and (base_loc is None or refined_extracted.governorate_name != base_loc.governorate_name)
                )
                or (
                    refined_extracted.district_name is not None
                    and (base_loc is None or refined_extracted.district_name != base_loc.district_name)
                )
                or bool(request.image_base64)
            )
            if is_platform_question:
                should_plan = False
            elif has_existing_plan:
                should_plan = has_valid_budget_currency and (
                    gemini_turn.action == "plan"
                    or has_refinement
                    or plan_inputs_changed
                )
            else:
                should_plan = has_valid_budget_currency and (
                    gemini_turn.action == "plan"
                    or (
                        has_subject
                        and (not self._is_greeting_message(request.message) or bool(request.image_base64))
                    )
                )

            if should_plan:
                precomputed = None
                if gemini_turn.plan_slots:
                    precomputed = GeminiPlannerIntent(
                        occasion_title=merged.occasion or "",
                        is_specific_item_request=gemini_turn.is_specific_item_request,
                        slots=gemini_turn.plan_slots,
                        expanded_terms=gemini_turn.expanded_terms,
                        welcome_summary="",
                    )
                plan_result = self._execute_plan(
                    request=request,
                    merged_context=merged,
                    removed_slot_keys=removed_slots,
                    precomputed_intent=precomputed,
                )
                if plan_result.nearest_match_used or not plan_result.selected_items:
                    reply = plan_result.summary
                elif plan_result.unfilled_slots and plan_result.selected_items:
                    first_missing = plan_result.unfilled_slots[0]
                    reply = f"{reply}\nملاحظة: {first_missing.reason}"
                return CoordinatorChatResponse(
                    action="plan",
                    reply=reply,
                    extracted_context=merged,
                    plan=plan_result,
                    suggested_replies=self._sanitize_suggested_replies(
                        gemini_turn.suggested_replies,
                        has_plan=True,
                    ),
                    source="gemini",
                )

            budget_options: list[BudgetOption] = []
            if (
                not is_platform_question
                and (merged.budget is None or merged.budget <= 0)
                and has_subject
                and request.candidates
                and (not self._is_greeting_message(request.message) or bool(request.image_base64))
            ):
                budget_options = self._estimate_budget_options(
                    candidates=request.candidates,
                    preferred_currency=merged.currency,
                )

            return CoordinatorChatResponse(
                action="chat",
                reply=reply,
                extracted_context=merged,
                plan=None,
                suggested_replies=self._filter_non_duplicate_suggestions(
                    gemini_turn.suggested_replies or (list(_PLATFORM_INQUIRY_SUGGESTIONS) if is_platform_question else None),
                    budget_options,
                    has_plan=has_existing_plan,
                ),
                budget_options=budget_options,
                source="gemini",
            )

        # Fallback path ONLY when Gemini is unavailable/unconfigured or fails
        fallback_entities = CoordinatorService._extract_entities(request.message)
        reset_match = bool(
            re.search(r"(?:غير المناسبة|مناسبة جديدة|تغيير المناسبة|بدء جديد)", request.message)
        )
        extracted = ChatExtractedContext(
            occasion=fallback_entities.occasion,
            budget=fallback_entities.budget,
            currency=fallback_entities.currency,
            preferences=fallback_entities.preferences,
            governorate_name=fallback_entities.governorate,
            district_name=fallback_entities.district,
            wants_reset_occasion=reset_match,
            visually_matched_product_ids=list(request.visually_matched_product_ids),
            guest_count=explicit_guest_count,
        )
        refined_extracted, removed_slots, has_refinement = (
            self._apply_deterministic_refinements(request, extracted, [])
        )
        merged = self._merge_contexts(request.context, refined_extracted)

        if deterministic_platform_inquiry and not has_refinement and merged.budget is None:
            return CoordinatorChatResponse(
                action="chat",
                reply=self._build_platform_inquiry_fallback_reply(
                    request.message,
                    request.active_categories,
                ),
                extracted_context=merged,
                plan=None,
                suggested_replies=list(_PLATFORM_INQUIRY_SUGGESTIONS),
                budget_options=[],
                source="fallback",
            )

        if (
            merged.budget is not None
            and merged.budget > 0
            and merged.currency in ("SAR", "YER")
            and (
                merged.occasion
                or merged.preferences
                or fallback_entities.product_type
                or has_refinement
                or bool(request.image_base64)
                or merged.guest_count is not None
            )
        ):
            plan_result = self._execute_plan(
                request=request,
                merged_context=merged,
                removed_slot_keys=removed_slots,
            )
            return CoordinatorChatResponse(
                action="plan",
                reply=plan_result.summary,
                extracted_context=merged,
                plan=plan_result,
                suggested_replies=list(_POST_PLAN_SUGGESTIONS),
                source="fallback",
            )

        fallback_has_subject = bool(
            merged.occasion
            or merged.preferences
            or fallback_entities.product_type
            or request.image_base64
            or merged.guest_count is not None
        )
        budget_options = []
        if (
            (merged.budget is None or merged.budget <= 0)
            and fallback_has_subject
            and request.candidates
            and (not self._is_greeting_message(request.message) or bool(request.image_base64))
        ):
            budget_options = self._estimate_budget_options(
                candidates=request.candidates,
                preferred_currency=merged.currency,
            )

        if merged.budget is not None and not merged.currency:
            fallback_reply = CURRENCY_CLARIFICATION_MESSAGE
            fallback_suggestions = list(_PRE_PLAN_SUGGESTIONS)
        elif budget_options:
            tiers_lines = " | ".join(
                f"{opt.label}: {_format_budget_number(opt.budget)} {opt.currency} ({opt.estimated_items_count} منتجات)"
                for opt in budget_options
            )
            guest_note = f" لـ {merged.guest_count} ضيفًا" if merged.guest_count else ""
            fallback_reply = (
                f"بناءً على أسعار منتجات الأسر المنتجة المتوفرة حاليًا{guest_note}، "
                f"هذه تقديرات الميزانية المقترحة لطلبك: {tiers_lines}. "
                "اختر الخيار المناسب وسأنسّق لك الباقة فورًا."
            )
            fallback_suggestions = self._filter_non_duplicate_suggestions(
                None,
                budget_options,
                has_plan=False,
            )
        elif (self._is_greeting_message(request.message) and not request.image_base64) or not fallback_has_subject:
            fallback_reply = _CHAT_FALLBACK_GREETING
            fallback_suggestions = list(_PRE_PLAN_SUGGESTIONS)
        else:
            fallback_reply = (
                f"جميل جدًا! لتجهيز أنسب باقة لـ «{merged.occasion or 'طلبك'}»، "
                "شاركي معي الميزانية التقريبية والعملة (ريال يمني أو سعودي) والمنطقة إن وجدت."
            )
            fallback_suggestions = list(_PRE_PLAN_SUGGESTIONS)

        return CoordinatorChatResponse(
            action="chat",
            reply=fallback_reply,
            extracted_context=merged,
            plan=None,
            suggested_replies=fallback_suggestions,
            budget_options=budget_options,
            source="fallback",
        )


_chat_service = CoordinatorChatService()


def get_chat_service() -> CoordinatorChatService:
    """إرجاع خدمة المحادثة التفاعلية المشتركة للمنسق الذكي."""
    return _chat_service
