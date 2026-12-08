"""منطق المنسق الذكي مع وضع احتياطي آمن."""

from __future__ import annotations

import re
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


class CoordinatorService:
    """منسق يستخدم Gemini مع fallback آمن."""

    def respond(self, request: CoordinatorRequest) -> CoordinatorResponse:
        """تحليل الرسالة مع العودة إلى fallback عند فشل Gemini."""
        if not request.subscription_active:
            return CoordinatorResponse(
                reply="لا يمكن بدء محادثة جديدة؛ يلزم وجود اشتراك فعال.",
                needs_clarification=False,
                entities=ExtractedEntities(),
                products=[],
                source="fallback",
            )

        message = request.message.strip()

        try:
            result = get_gemini_service().respond(message)

            return CoordinatorResponse(
                reply=result.reply,
                needs_clarification=result.needs_clarification,
                clarification_question=result.clarification_question,
                entities=result.entities,
                products=[],
                source="llm",
            )
        except Exception:
            return self._fallback_response(message)

    def check_llm(self) -> str:
        """التحقق من إنشاء عميل Gemini."""
        service = get_gemini_service()
        return service.model.model

    def _fallback_response(self, message: str) -> CoordinatorResponse:
        """رد احتياطي يستخرج البيانات المذكورة صراحة فقط."""
        entities = self._extract_entities(message)
        occasion = entities.occasion

        if occasion is None:
            return CoordinatorResponse(
                reply=OCCASION_CLARIFICATION_MESSAGE,
                needs_clarification=True,
                clarification_question=OCCASION_CLARIFICATION_MESSAGE,
                entities=entities,
                products=[],
                source="fallback",
            )

        return CoordinatorResponse(
            reply=(
                f"فهمت أن المناسبة هي: {occasion}. "
                "ما نوع الهدية أو المنتج الذي تبحثين عنه؟"
            ),
            needs_clarification=True,
            clarification_question="ما نوع الهدية أو المنتج الذي تبحثين عنه؟",
            entities=entities,
            products=[],
            source="fallback",
        )

    @staticmethod
    def _extract_entities(message: str) -> ExtractedEntities:
        """استخراج البيانات الواضحة دون افتراض قيم غير مذكورة."""
        occasion = next(
            (item for item in COMMON_OCCASIONS if item in message),
            None,
        )

        product_type = next(
            (item for item in PRODUCT_TYPES if item in message),
            None,
        )

        budget = None
        budget_match = re.search(
            r"(?:ميزانية|بميزانية)\s*[:\-]?\s*([0-9٠-٩]+(?:[.,][0-9٠-٩]+)?)",
            message,
        )
        if budget_match:
            raw_budget = budget_match.group(1)
            raw_budget = raw_budget.translate(
                str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
            ).replace(",", ".")
            budget = Decimal(raw_budget)

        governorate = next(
            (item for item in GOVERNORATES if item in message),
            None,
        )

        district = None
        district_match = re.search(
            r"مديرية\s+([^،,؛;\n]+)",
            message,
        )
        if district_match:
            district = district_match.group(1).strip()

        return ExtractedEntities(
            occasion=occasion,
            product_type=product_type,
            budget=budget,
            governorate=governorate,
            district=district,
        )


_coordinator_service = CoordinatorService()


def get_coordinator_service() -> CoordinatorService:
    """إرجاع خدمة المنسق المشتركة."""
    return _coordinator_service
