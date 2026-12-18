"""منطق المنسق الذكي مع وضع احتياطي آمن."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from prompts.occasions import (
    COMMON_OCCASIONS,
    OCCASION_CLARIFICATION_MESSAGE,
)
from schemas.coordinator import (
    CoordinatorRequest,
    CoordinatorResponse,
    ExtractedEntities,
)
from services.gemini_service import get_gemini_service


PRODUCT_TYPES = (
    "عطر",
    "عطور",
    "ملابس",
    "فستان",
    "حقيبة",
    "ساعة",
    "حلويات",
    "ورد",
    "زهور",
    "إكسسوار",
    "اكسسوار",
)

GOVERNORATES = (
    "صنعاء",
    "عدن",
    "تعز",
    "إب",
    "الحديدة",
    "حضرموت",
    "ذمار",
    "حجة",
    "عمران",
    "المحويت",
    "صعدة",
    "مأرب",
    "شبوة",
    "لحج",
    "أبين",
    "البيضاء",
    "الجوف",
    "ريمة",
    "الضالع",
    "سقطرى",
)

CURRENCY_CLARIFICATION_MESSAGE = "هل الميزانية بالريال اليمني أم بالريال السعودي؟"
PRODUCT_TYPE_CLARIFICATION_MESSAGE = "ما نوع المنتج أو الهدية التي تبحثين عنها؟"

_BOUNDARY_PREFIX = r"(?:^|[\s،,;:.!?()\[\]\"'\-])(?:و|ف|ب|ك|ل|لل)?(?:ال)?"
_BOUNDARY_SUFFIX = r"(?:ًا|ا)?(?=$|[\s،,;:.!?()\[\]\"'\-])"
_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


class CoordinatorService:
    """منسق يستخدم Gemini مع fallback آمن."""

    SEARCH_INTENT_PHRASES = (
        "أريد",
        "أبحث",
        "ابحث",
        "محتاج",
        "محتاجة",
        "احتاج",
        "أحتاج",
        "بغيت",
        "رشح",
        "اقترح",
        "توصية",
        "أعطنا",
        "اعطني",
        "بدي",
        "أشتي",
        "اشتي",
        "أبغى",
        "ابغى",
        "عايز",
        "عايزة",
    )

    def respond(self, request: CoordinatorRequest) -> CoordinatorResponse:
        """تحليل الرسالة مع العودة إلى fallback عند فشل Gemini."""
        if not request.subscription_active:
            return CoordinatorResponse(
                reply="لا يمكن بدء محادثة جديدة؛ يلزم وجود اشتراك فعال.",
                needs_clarification=False,
                entities=ExtractedEntities(),
                products=[],
                ready_for_search=False,
                subscription_required=True,
                source="fallback",
            )

        message = request.message.strip()

        try:
            result = get_gemini_service().respond(message)
            response = CoordinatorResponse(
                reply=result.reply,
                needs_clarification=result.needs_clarification,
                clarification_question=result.clarification_question,
                entities=ExtractedEntities.model_validate(result.entities),
                products=[],
                source="llm",
            )
        except Exception:
            response = self._fallback_response(request, message)

        return self._apply_search_readiness(request, message, response)

    def check_llm(self) -> str:
        """التحقق من إنشاء عميل Gemini."""
        service = get_gemini_service()
        return service.model.model

    @staticmethod
    def _normalize_arabic(text: str) -> str:
        """توحيد الحروف العربية وإزالة التشكيل والتطويل."""
        cleaned = "".join(
            char
            for char in text.lower()
            if char != "\u0640" and unicodedata.category(char) != "Mn"
        )
        return (
            cleaned.replace("أ", "ا")
            .replace("إ", "ا")
            .replace("آ", "ا")
        )

    @classmethod
    def _contains_term(cls, text: str, term: str) -> bool:
        """مطابقة المصطلح على حدود الكلمات العربية دون تطابق جزئي."""
        normalized_text = cls._normalize_arabic(text)
        normalized_term = cls._normalize_arabic(term)
        pattern = f"{_BOUNDARY_PREFIX}{re.escape(normalized_term)}{_BOUNDARY_SUFFIX}"
        return re.search(pattern, normalized_text) is not None

    @classmethod
    def _user_turns(
        cls,
        request: CoordinatorRequest,
        message: str,
    ) -> list[str]:
        """ترتيب رسائل المستخدم في الجلسة من الأقدم إلى الأحدث."""
        history_user_messages = [
            item.content
            for item in request.history
            if item.role == "user"
        ]
        return [*history_user_messages, message]

    @classmethod
    def _has_search_intent(cls, message: str) -> bool:
        """التحقق من وجود نية بحث واضحة في رسالة المستخدم."""
        return any(
            cls._contains_term(message, phrase)
            for phrase in cls.SEARCH_INTENT_PHRASES
        )

    @classmethod
    def _explicit_currency(cls, message: str) -> str | None:
        """استخراج العملة المذكورة صراحةً فقط (SAR أو YER)."""
        normalized = cls._normalize_arabic(message)
        tokens = (
            normalized.replace("،", " ")
            .replace(",", " ")
            .replace(".", " ")
            .replace(":", " ")
            .replace("؛", " ")
            .replace("؟", " ")
            .split()
        )

        sar_mentioned = (
            "sar" in tokens
            or "ر.س" in tokens
            or "ريال سعودي" in normalized
            or "الريال السعودي" in normalized
            or "سعودي" in tokens
            or "سعوديه" in tokens
            or "سعودية" in tokens
        )
        yer_mentioned = (
            "yer" in tokens
            or "ر.ي" in tokens
            or "ريال يمني" in normalized
            or "الريال اليمني" in normalized
            or "يمني" in tokens
            or "يمنيه" in tokens
            or "يمنية" in tokens
        )

        if sar_mentioned == yer_mentioned:
            return None
        return "SAR" if sar_mentioned else "YER"

    @classmethod
    def _extract_budget(cls, message: str) -> Decimal | None:
        """استخراج قيمة الميزانية الصريحة من رسالة المستخدم."""
        normalized = cls._normalize_arabic(message).translate(_DIGIT_MAP)
        match = re.search(
            r"(?:ميزانية|بميزانية|ميزانيه|بميزانيه|بحدود)\s*[:\-=]?\s*"
            r"([0-9]+(?:[.,][0-9]+)?)",
            normalized,
        )
        if not match:
            return None

        raw_number = match.group(1).replace(",", ".").strip(".")
        if not raw_number:
            return None
        return Decimal(raw_number)

    @staticmethod
    def _extract_district(message: str) -> str | None:
        """استخراج اسم المديرية عند ذكرها صراحةً دون ابتلاع بقية الجملة."""
        match = re.search(
            r"مديرية\s+([^،,؛;\n.]+?)(?=\s+(?:بميزانية|ميزانية|بميزانيه|"
            r"ميزانيه|بسعر|بحدود|ريال|في\s+|من\s+|لـ)|[،,؛;\n.]|$)",
            message,
        )
        if not match:
            return None
        district = match.group(1).strip()
        return district or None

    def _apply_search_readiness(
        self,
        request: CoordinatorRequest,
        message: str,
        response: CoordinatorResponse,
    ) -> CoordinatorResponse:
        """تطبيق قواعد جاهزية البحث والعملة على مخرجات Gemini أو fallback."""
        user_turns = self._user_turns(request, message)
        entities = ExtractedEntities.model_validate(response.entities)

        explicit_currency = None
        for turn in reversed(user_turns):
            explicit_currency = self._explicit_currency(turn)
            if explicit_currency is not None:
                break

        if explicit_currency is not None:
            entities = entities.model_copy(update={"currency": explicit_currency})
        elif response.source == "fallback":
            entities = entities.model_copy(update={"currency": None})

        has_search_intent = any(self._has_search_intent(turn) for turn in user_turns)
        has_explicit_budget = any(
            self._extract_budget(turn) is not None for turn in user_turns
        )

        needs_clarification = response.needs_clarification
        clarification_question = response.clarification_question
        reply = response.reply

        if entities.budget is not None and entities.currency is None:
            if (
                response.source == "fallback"
                or has_explicit_budget
                or has_search_intent
            ):
                clarification_question = CURRENCY_CLARIFICATION_MESSAGE
                reply = clarification_question
                needs_clarification = True
        elif has_search_intent and not entities.product_type:
            clarification_question = PRODUCT_TYPE_CLARIFICATION_MESSAGE
            reply = clarification_question
            needs_clarification = True

        ready_for_search = bool(
            request.subscription_active
            and has_search_intent
            and entities.product_type
            and (entities.budget is None or entities.currency is not None)
        )

        return response.model_copy(
            update={
                "entities": entities,
                "reply": reply,
                "needs_clarification": needs_clarification,
                "clarification_question": clarification_question,
                "ready_for_search": ready_for_search,
                "subscription_required": False,
            }
        )

    def _fallback_response(
        self,
        request: CoordinatorRequest,
        message: str,
    ) -> CoordinatorResponse:
        """رد احتياطي يستخرج البيانات المذكورة صراحةً عبر الجلسة فقط."""
        entities = self._extract_entities_from_turns(
            self._user_turns(request, message)
        )
        occasion = entities.occasion

        if entities.product_type:
            return CoordinatorResponse(
                reply=(
                    f"فهمت أنك تبحثين عن {entities.product_type}. "
                    "عند توفر نتائج مناسبة من النظام سأعرضها لك من الكتالوج الحقيقي."
                ),
                needs_clarification=False,
                entities=entities,
                products=[],
                source="fallback",
            )

        if occasion is not None:
            return CoordinatorResponse(
                reply=(
                    f"فهمت أن المناسبة هي: {occasion}. "
                    f"{PRODUCT_TYPE_CLARIFICATION_MESSAGE}"
                ),
                needs_clarification=True,
                clarification_question=PRODUCT_TYPE_CLARIFICATION_MESSAGE,
                entities=entities,
                products=[],
                source="fallback",
            )

        return CoordinatorResponse(
            reply=OCCASION_CLARIFICATION_MESSAGE,
            needs_clarification=True,
            clarification_question=OCCASION_CLARIFICATION_MESSAGE,
            entities=entities,
            products=[],
            source="fallback",
        )

    @classmethod
    def _extract_entities_from_turns(
        cls,
        turns: list[str],
    ) -> ExtractedEntities:
        """تجميع الكيانات المذكورة صراحةً من الأحدث إلى الأقدم في رسائل المستخدم."""
        occasion = None
        product_type = None
        budget = None
        currency = None
        governorate = None
        district = None

        for turn in reversed(turns):
            extracted = cls._extract_entities(turn)
            if occasion is None:
                occasion = extracted.occasion
            if product_type is None:
                product_type = extracted.product_type
            if budget is None:
                budget = extracted.budget
            if currency is None:
                currency = extracted.currency
            if governorate is None:
                governorate = extracted.governorate
            if district is None:
                district = extracted.district

        return ExtractedEntities(
            occasion=occasion,
            product_type=product_type,
            budget=budget,
            currency=currency,
            governorate=governorate,
            district=district,
        )

    @classmethod
    def _extract_entities(cls, message: str) -> ExtractedEntities:
        """استخراج البيانات الواضحة دون افتراض قيم غير مذكورة."""
        occasion = next(
            (item for item in COMMON_OCCASIONS if cls._contains_term(message, item)),
            None,
        )

        product_type = next(
            (item for item in PRODUCT_TYPES if cls._contains_term(message, item)),
            None,
        )

        budget = cls._extract_budget(message)
        currency = cls._explicit_currency(message)

        governorate = next(
            (item for item in GOVERNORATES if cls._contains_term(message, item)),
            None,
        )

        district = cls._extract_district(message)

        return ExtractedEntities(
            occasion=occasion,
            product_type=product_type,
            budget=budget,
            currency=currency,
            governorate=governorate,
            district=district,
        )


_coordinator_service = CoordinatorService()


def get_coordinator_service() -> CoordinatorService:
    """إرجاع خدمة المنسق المشتركة."""
    return _coordinator_service
