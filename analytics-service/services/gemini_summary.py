"""طبقة الصياغة الذكية الاختيارية للتحليلات عبر Gemini REST مع التحقق من عدم اختلاق الأرقام."""

from __future__ import annotations

import json
import logging
import os
import re
import urllib.error
import urllib.request

from pydantic import BaseModel, Field

from config import ANALYTICS_TIMEOUT, GOOGLE_API_KEY, SUMMARY_MODEL_NAME
from schemas.analytics import Recommendation


logger = logging.getLogger(__name__)

ANALYTICS_LLM_TIMEOUT_SECONDS = 5.0
FAST_ANALYTICS_MODELS: tuple[str, ...] = (
    "gemini-3.1-flash-lite-preview",
    "gemini-flash-lite-latest",
    "gemini-3-flash-preview",
)

_NUMBER_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?")
_SENSITIVE_PATTERNS = (
    "google_api_key",
    "ai_internal_token",
    "system_prompt",
    "bearer ",
)


class _GeminiAnalyticsOutput(BaseModel):
    summary: str = Field(min_length=10, max_length=1500)
    recommendations: list[Recommendation] = Field(default_factory=list, min_length=1, max_length=8)


def resolve_analytics_llm_credentials() -> tuple[str, str] | None:
    """قراءة مفتاح ونموذج Gemini ديناميكيًا عند توفرهما في البيئة."""
    env_key = os.getenv("GOOGLE_API_KEY")
    api_key = (env_key if env_key is not None else GOOGLE_API_KEY or "").strip()
    env_model = os.getenv("SUMMARY_MODEL_NAME")
    model_name = (
        env_model if env_model is not None else SUMMARY_MODEL_NAME or ""
    ).strip()
    if not api_key or not model_name or model_name == "pending-model":
        return None
    return api_key, model_name


def _extract_numeric_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in _NUMBER_TOKEN_RE.findall(text):
        normalized = raw.replace(",", "")
        tokens.add(normalized)
        if "." in normalized:
            stripped = normalized.rstrip("0").rstrip(".")
            if stripped:
                tokens.add(stripped)
        elif normalized.isdigit():
            tokens.add(str(int(normalized)))
    return tokens


def _contains_ungrounded_numbers(output_text: str, grounded_source_text: str) -> bool:
    allowed = _extract_numeric_tokens(grounded_source_text)
    for num in _extract_numeric_tokens(output_text):
        if num not in allowed:
            return True
    return False


def _has_sensitive_leak(text: str) -> bool:
    lowered = text.lower()
    return any(pattern in lowered for pattern in _SENSITIVE_PATTERNS)


def refine_analytics_with_gemini(
    *,
    scope: str,
    metrics_payload: dict,
    fallback_summary: str,
    fallback_recommendations: list[Recommendation],
    grounded_extra: str = "",
) -> tuple[str, list[Recommendation]] | None:
    """صياغة تشخيصية ذكية عبر Gemini بالاستناد الصارم إلى المؤشرات والتوصيات المستلمة فقط."""
    creds = resolve_analytics_llm_credentials()
    if creds is None:
        return None
    api_key, model_name = creds

    metrics_json = json.dumps(metrics_payload, ensure_ascii=False)
    recs_json = json.dumps(
        [rec.model_dump(mode="json") for rec in fallback_recommendations],
        ensure_ascii=False,
    )
    grounded_corpus = f"{metrics_json} {recs_json} {fallback_summary} {grounded_extra} 20 100 0"

    system_instruction = (
        "أنت محلل بيانات ذكي وتشخيصي لمنصة «نتاج» للأسر المنتجة.\n"
        f"النطاق الحالي: {'تحليل متجر تاجر' if scope == 'merchant' else 'تحليل الإدارة الشاملة للمنصة'}.\n"
        "قواعد صارمة غير قابلة للتجاوز:\n"
        "1. اعتمد فقط على الأرقام والحقول الموجودة في <metrics_json> و<base_recommendations_json>.\n"
        "2. يُمنع منعًا باتًا اختراع أي أرقام أو نسب أو أسماء منتجات أو محافظات غير موجودة في المدخلات، ولا تدمج SAR مع YER أبدًا. اكتب رمزي العملة SAR وYER مباشرة بعد كل مبلغ (مثال: 450.25 SAR و120000.50 YER).\n"
        "3. قدّم ملخصًا تشخيصيًا عربيًا واضحًا واحترافيًا وعمليًا، وأعد صياغة أو ترتيب التوصيات بأسلوب تنفيذي مفيد مع الإبقاء على based_on_metrics بدقة من أسماء الحقول الحقيقية.\n"
        "4. أعد JSON فقط بالبنية: {\"summary\": \"...\", \"recommendations\": [{\"title\": \"...\", \"recommendation\": \"...\", \"reason\": \"...\", \"priority\": \"high|medium|low\", \"based_on_metrics\": [\"...\"]}]}"
    )

    user_prompt = (
        f"المؤشرات الحقيقية:\n<metrics_json>\n{metrics_json}\n</metrics_json>\n\n"
        f"التوصيات الأولية الحتمية:\n<base_recommendations_json>\n{recs_json}\n</base_recommendations_json>\n\n"
        f"الملخص المرجعي:\n{fallback_summary}"
    )

    failover_models: list[str] = []
    for candidate_model in (model_name, *FAST_ANALYTICS_MODELS):
        clean_model = (candidate_model or "").strip()
        if clean_model and clean_model != "pending-model" and clean_model not in failover_models:
            failover_models.append(clean_model)

    timeout_sec = min(float(ANALYTICS_TIMEOUT), ANALYTICS_LLM_TIMEOUT_SECONDS)
    parsed: _GeminiAnalyticsOutput | None = None
    for candidate_model in failover_models:
        generation_config: dict = {
            "temperature": 0.2,
            "maxOutputTokens": 900,
            "responseMimeType": "application/json",
        }
        if "gemini-3" in candidate_model or "gemini-2.5" in candidate_model:
            generation_config["thinkingConfig"] = {"thinkingBudget": 0}

        body = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": generation_config,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{candidate_model}:generateContent"
        )
        req = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                raw_response = json.loads(resp.read().decode("utf-8"))
            candidates = raw_response.get("candidates") or []
            parts = (candidates[0].get("content") or {}).get("parts") or []
            raw_text = "".join(str(p.get("text", "")) for p in parts).strip()
            if not raw_text:
                continue
            parsed = _GeminiAnalyticsOutput.model_validate_json(raw_text)
            break
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError, OSError) as exc:
            logger.warning(
                "Analytics Gemini refinement attempt failed; model=%s error_type=%s",
                candidate_model,
                type(exc).__name__,
            )
            continue
        except Exception as exc:
            logger.warning(
                "Analytics Gemini refinement error; model=%s error_type=%s",
                candidate_model,
                type(exc).__name__,
            )
            continue

    if parsed is None:
        return None

    combined_output = parsed.summary + " " + " ".join(
        f"{r.title} {r.recommendation} {r.reason}" for r in parsed.recommendations
    )
    if _has_sensitive_leak(combined_output):
        return None
    if _contains_ungrounded_numbers(combined_output, grounded_corpus):
        logger.warning("Rejected ungrounded numeric claim from analytics LLM output")
        return None

    def _normalize_currency_labels(text: str) -> str:
        text = re.sub(r"(\d+(?:[.,]\d+)?)\s*(?:ريال سعودي|ر\.س)", r"\1 SAR", text)
        text = re.sub(r"(\d+(?:[.,]\d+)?)\s*(?:ريال يمني|ر\.ي)", r"\1 YER", text)
        return text.strip()

    normalized_summary = _normalize_currency_labels(parsed.summary)

    # Preserve exact deterministic priorities and based_on_metrics guarantees when aligning 1:1
    if len(parsed.recommendations) == len(fallback_recommendations):
        aligned_recs = [
            Recommendation(
                title=llm_rec.title,
                recommendation=_normalize_currency_labels(llm_rec.recommendation),
                reason=_normalize_currency_labels(llm_rec.reason),
                priority=base_rec.priority,
                based_on_metrics=base_rec.based_on_metrics,
            )
            for llm_rec, base_rec in zip(parsed.recommendations, fallback_recommendations)
        ]
        return normalized_summary, aligned_recs

    return normalized_summary, parsed.recommendations
