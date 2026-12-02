"""منطق المنسق الذكي مع وضع احتياطي آمن."""

from __future__ import annotations

from schemas.coordinator import (
    CoordinatorRequest,
    CoordinatorResponse,
    ExtractedEntities,
)
from prompts.occasions import (
    COMMON_OCCASIONS,
    OCCASION_CLARIFICATION_MESSAGE,
)


class CoordinatorService:
    """منسق آمن لا يخترع منتجات أو أسعارًا."""

    def respond(self, request: CoordinatorRequest) -> CoordinatorResponse:
        """تحليل الرسالة وإرجاع رد آمن دون LLM حاليًا."""
        if not request.subscription_active:
            return CoordinatorResponse(
                reply="لا يمكن بدء محادثة جديدة؛ يلزم وجود اشتراك فعال.",
                needs_clarification=False,
                entities=ExtractedEntities(),
                products=[],
                source="fallback",
            )

        message = request.message.strip()
        occasion = next(
            (item for item in COMMON_OCCASIONS if item in message),
            None,
        )

        entities = ExtractedEntities(occasion=occasion)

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


_coordinator_service = CoordinatorService()


def get_coordinator_service() -> CoordinatorService:
    """إرجاع خدمة المنسق المشتركة."""
    return _coordinator_service
