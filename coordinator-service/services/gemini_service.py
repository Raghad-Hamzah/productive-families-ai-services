"""خدمة تحليل رسائل المستخدم باستخدام Gemini وإرجاع مخرجات منظمة."""

from __future__ import annotations

import threading

from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from config import (
    COORDINATOR_TIMEOUT,
    GOOGLE_API_KEY,
    LLM_MODEL_NAME,
)
from prompts.system_prompt import SYSTEM_PROMPT
from schemas.coordinator import ExtractedEntities


class GeminiCoordinatorOutput(BaseModel):
    """المخرجات المنظمة من نموذج Gemini."""

    entities: ExtractedEntities
    reply: str
    needs_clarification: bool
    clarification_question: str | None = None


class GeminiService:
    """عميل Gemini الخاص بخدمة المنسق الذكي."""

    def __init__(self) -> None:
        if not GOOGLE_API_KEY:
            raise RuntimeError("GOOGLE_API_KEY is not configured")

        if not LLM_MODEL_NAME or LLM_MODEL_NAME == "pending-model":
            raise RuntimeError("LLM_MODEL_NAME is not configured")

        self.model = ChatGoogleGenerativeAI(
            model=LLM_MODEL_NAME,
            google_api_key=GOOGLE_API_KEY,
            temperature=0,
            max_output_tokens=512,
            timeout=COORDINATOR_TIMEOUT,
            max_retries=0,
        )

        self.structured_model = self.model.with_structured_output(
            GeminiCoordinatorOutput,
        )

    def respond(self, message: str) -> GeminiCoordinatorOutput:
        """إرسال رسالة المستخدم إلى Gemini وإرجاع استجابة منظمة."""

        prompt = (
            f"{SYSTEM_PROMPT}\n\n"
            "حلل رسالة المستخدم العربية التالية واستخرج المتطلبات منها.\n"
            "لا تخترع أي منتجات أو أسعار أو عروض. "
            "يجب أن تأتي بيانات المنتجات من Backend فقط.\n\n"
            f"رسالة المستخدم:\n{message}"
        )

        result = self.structured_model.invoke(prompt)

        if isinstance(result, GeminiCoordinatorOutput):
            return result

        return GeminiCoordinatorOutput.model_validate(result)


_gemini_service: GeminiService | None = None
_gemini_service_lock = threading.Lock()


def get_gemini_service() -> GeminiService:
    """إرجاع نسخة مشتركة من خدمة Gemini بأمان عند التزامن."""

    global _gemini_service

    if _gemini_service is None:
        with _gemini_service_lock:
            if _gemini_service is None:
                _gemini_service = GeminiService()

    return _gemini_service
