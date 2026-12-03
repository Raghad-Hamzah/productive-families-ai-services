"""ط®ط¯ظ…ط© ط§ظ„ط§طھطµط§ظ„ ط¨ظ†ظ…ظˆط°ط¬ Gemini ظˆط¥ط±ط¬ط§ط¹ ظ…ط®ط±ط¬ط§طھ ظ…ظ†ط¸ظ…ط©."""

from __future__ import annotations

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
    """ط§ظ„ظ…ط®ط±ط¬ط§طھ ط§ظ„ظ…ظ†ط¸ظ…ط© ط§ظ„ظ…ط·ظ„ظˆط¨ط© ظ…ظ† Gemini."""

    entities: ExtractedEntities
    reply: str
    needs_clarification: bool
    clarification_question: str | None = None


class GeminiService:
    """ط¹ظ…ظٹظ„ Gemini ط§ظ„ط®ط§طµ ط¨ط®ط¯ظ…ط© ط§ظ„ظ…ظ†ط³ظ‚."""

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
        """طھط­ظ„ظٹظ„ ط±ط³ط§ظ„ط© ط§ظ„ظ…ط³طھط®ط¯ظ… ط¨ط§ط³طھط®ط¯ط§ظ… Gemini."""
        prompt = (
            f"{SYSTEM_PROMPT}\n\n"
            "ط­ظ„ظ‘ظ„ ط±ط³ط§ظ„ط© ط§ظ„ظ…ط³طھط®ط¯ظ… ط§ظ„طھط§ظ„ظٹط© ظپظ‚ط·.\n"
            "ظ„ط§ طھظ†ط´ط¦ ظ…ظ†طھط¬ط§طھ ط£ظˆ ط£ط³ط¹ط§ط±ظ‹ط§. ط§طھط±ظƒ products ظ„ظ„ظ€ Backend.\n\n"
            f"ط±ط³ط§ظ„ط© ط§ظ„ظ…ط³طھط®ط¯ظ…:\n{message}"
        )

        result = self.structured_model.invoke(prompt)

        if isinstance(result, GeminiCoordinatorOutput):
            return result

        return GeminiCoordinatorOutput.model_validate(result)


_gemini_service: GeminiService | None = None


def get_gemini_service() -> GeminiService:
    """ط¥ط±ط¬ط§ط¹ ط¹ظ…ظٹظ„ Gemini ظ…ط´طھط±ظƒ."""
    global _gemini_service

    if _gemini_service is None:
        _gemini_service = GeminiService()

    return _gemini_service

