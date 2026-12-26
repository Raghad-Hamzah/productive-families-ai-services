"""نماذج التحقق لعقود تخطيط باقات المناسبات واستبدال العناصر (Phase 1)."""

from __future__ import annotations

import base64
import binascii
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from schemas.coordinator import ConversationMessage


MAX_IMAGE_BYTES = 5 * 1024 * 1024
SUPPORTED_IMAGE_MIME_TYPES = frozenset(
    {"image/jpeg", "image/png", "image/webp", "image/gif"}
)
_DATA_URL_IMAGE_RE = re.compile(
    r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$",
    flags=re.DOTALL | re.IGNORECASE,
)


def _normalize_image_mime(mime_type: str | None) -> str | None:
    if mime_type is None:
        return None
    cleaned = mime_type.split(";")[0].strip().lower()
    if cleaned == "image/jpg":
        cleaned = "image/jpeg"
    return cleaned or None


class TargetLocation(BaseModel):
    """الموقع الجغرافي المستهدف للمناسبة."""

    governorate_id: int | None = Field(default=None, gt=0)
    governorate_name: str | None = None
    district_id: int | None = Field(default=None, gt=0)
    district_name: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None

    @field_validator("governorate_name", "district_name", mode="before")
    @classmethod
    def strip_names(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ActiveCategoryInput(BaseModel):
    """تصنيف فعّال قادم من قاعدة بيانات Backend."""

    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class PlannerCandidate(BaseModel):
    """مرشح منتج حقيقي قادم من Django Backend."""

    product_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=300)
    description: str = ""
    category_id: int = Field(gt=0)
    category_name: str = Field(min_length=1, max_length=200)
    store_id: int = Field(gt=0)
    store_name: str = Field(min_length=1, max_length=255)
    store_district_id: int | None = Field(default=None, gt=0)
    store_district_name: str | None = None
    store_governorate_id: int | None = Field(default=None, gt=0)
    store_governorate_name: str | None = None
    store_latitude: Decimal | None = None
    store_longitude: Decimal | None = None
    original_price: Decimal = Field(ge=0)
    effective_price: Decimal = Field(ge=0)
    currency: Literal["SAR", "YER"]
    quantity: int = Field(ge=0)
    has_active_offer: bool = False
    likes_count: int = Field(default=0, ge=0)
    is_verified_store: bool = False

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> str:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else str(value)

    @field_validator(
        "name",
        "category_name",
        "store_name",
        "store_district_name",
        "store_governorate_name",
        mode="before",
    )
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CurrentPlanItemInput(BaseModel):
    """عنصر موجود حاليًا في الباقة لدعم التعديل والتثبيت بالمحادثة."""

    slot_key: str = Field(min_length=1, max_length=100)
    product_id: int = Field(gt=0)
    category_id: int | None = Field(default=None, gt=0)

    @field_validator("slot_key", mode="before")
    @classmethod
    def strip_slot_key(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CoordinatorPlanRequest(BaseModel):
    """طلب تخطيط باقة مناسبة متكاملة من المنسق الذكي."""

    occasion: str = ""
    message: str = Field(default="", max_length=4000)
    budget: Decimal = Field(ge=0)
    currency: Literal["SAR", "YER"]
    target_location: TargetLocation | None = None
    preferences: list[str] = Field(default_factory=list)
    active_categories: list[ActiveCategoryInput] = Field(default_factory=list)
    candidates: list[PlannerCandidate] = Field(default_factory=list)
    locked_product_ids: list[int] = Field(default_factory=list)
    excluded_product_ids: list[int] = Field(default_factory=list)
    removed_slot_keys: list[str] = Field(default_factory=list)
    current_plan_items: list[CurrentPlanItemInput] = Field(default_factory=list)
    single_store_preferred: bool = False
    price_mode: Literal["balanced", "cheaper", "premium"] = "balanced"
    visually_matched_product_ids: list[int] = Field(default_factory=list)
    guest_count: int | None = Field(default=None, ge=1, le=5000)

    @field_validator("visually_matched_product_ids", mode="before")
    @classmethod
    def clean_visually_matched_ids(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [int(v) for v in value if isinstance(v, (int, str)) and str(v).isdigit() and int(v) > 0]
        return value

    @field_validator("occasion", "message", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> str:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else str(value)

    @field_validator("preferences", mode="before")
    @classmethod
    def clean_preferences(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return value

    @model_validator(mode="after")
    def require_occasion_or_message(self) -> "CoordinatorPlanRequest":
        if not self.occasion and not self.message:
            raise ValueError("occasion or message is required")
        return self


class SelectedPlanItem(BaseModel):
    """عنصر مختار ضمن الباقة من المرشحين الحقيقيين فقط."""

    slot_key: str
    slot_label: str
    product_id: int = Field(gt=0)
    geo_priority: Literal["same_district", "same_governorate", "other"]
    match_reason: str
    score: float = Field(ge=0.0, le=1.0)


class UnfilledSlot(BaseModel):
    """عنصر من عناصر المناسبة تعذر تغطيته ضمن القيود الحالية."""

    slot_key: str
    slot_label: str
    reason: str


class CoordinatorPlanResponse(BaseModel):
    """استجابة تخطيط الباقة الذكية."""

    occasion: str
    summary: str
    selected_items: list[SelectedPlanItem]
    unfilled_slots: list[UnfilledSlot] = Field(default_factory=list)
    planning_mode: Literal[
        "hybrid-gemini+solver",
        "constraint-solver-fallback",
    ] = "constraint-solver-fallback"
    nearest_match_used: bool = False
    source: Literal["coordinator-service"] = "coordinator-service"


class CoordinatorSwapRequest(BaseModel):
    """طلب استبدال عنصر واحد في الباقة مع احترام الميزانية المتبقية."""

    slot_key: str = Field(min_length=1, max_length=100)
    target_product_id: int = Field(gt=0)
    category_id: int | None = Field(default=None, gt=0)
    remaining_budget: Decimal = Field(ge=0)
    currency: Literal["SAR", "YER"]
    target_location: TargetLocation | None = None
    preferences: list[str] = Field(default_factory=list)
    excluded_product_ids: list[int] = Field(default_factory=list)
    candidates: list[PlannerCandidate] = Field(default_factory=list)

    @field_validator("slot_key", mode="before")
    @classmethod
    def strip_slot_key(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class SwapAlternative(BaseModel):
    """بديل مرشح لعنصر الباقة."""

    product_id: int = Field(gt=0)
    geo_priority: Literal["same_district", "same_governorate", "other"]
    match_reason: str
    score: float = Field(ge=0.0, le=1.0)


class CoordinatorSwapResponse(BaseModel):
    """استجابة بدائل استبدال العنصر."""

    slot_key: str
    alternatives: list[SwapAlternative]
    source: Literal["coordinator-service"] = "coordinator-service"


class ChatAccumulatedContext(BaseModel):
    """السياق المجمّع عبر أدوار المحادثة بين المستخدم والمنسق."""

    occasion: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    currency: Literal["SAR", "YER"] | None = None
    target_location: TargetLocation | None = None
    preferences: list[str] = Field(default_factory=list)
    excluded_product_ids: list[int] = Field(default_factory=list)
    locked_product_ids: list[int] = Field(default_factory=list)
    current_plan_items: list[CurrentPlanItemInput] = Field(default_factory=list)
    single_store_preferred: bool = False
    price_mode: Literal["balanced", "cheaper", "premium"] = "balanced"
    visually_matched_product_ids: list[int] = Field(default_factory=list)
    guest_count: int | None = Field(default=None, ge=1, le=5000)

    @field_validator("visually_matched_product_ids", mode="before")
    @classmethod
    def clean_visually_matched_ids(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [int(v) for v in value if isinstance(v, (int, str)) and str(v).isdigit() and int(v) > 0]
        return value

    @field_validator("occasion", mode="before")
    @classmethod
    def strip_occasion(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("preferences", mode="before")
    @classmethod
    def clean_preferences(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return value

    @field_validator(
        "excluded_product_ids",
        "locked_product_ids",
        "current_plan_items",
        mode="before",
    )
    @classmethod
    def default_empty_lists(cls, value: object) -> object:
        return [] if value is None else value

    @field_validator("single_store_preferred", mode="before")
    @classmethod
    def default_single_store(cls, value: object) -> object:
        return False if value is None else value

    @field_validator("price_mode", mode="before")
    @classmethod
    def default_price_mode(cls, value: object) -> object:
        return "balanced" if value is None else value


class ChatExtractedContext(BaseModel):
    """القيم المستخلصة من رسالة العميل لحفظها وتمريرها في الأدوار التالية."""

    occasion: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    currency: Literal["SAR", "YER"] | None = None
    preferences: list[str] = Field(default_factory=list)
    governorate_name: str | None = None
    district_name: str | None = None
    wants_reset_occasion: bool = False
    locked_product_ids: list[int] = Field(default_factory=list)
    excluded_product_ids: list[int] = Field(default_factory=list)
    single_store_preferred: bool = False
    price_mode: Literal["balanced", "cheaper", "premium"] = "balanced"
    visually_matched_product_ids: list[int] = Field(default_factory=list)
    guest_count: int | None = Field(default=None, ge=1, le=5000)

    @field_validator("visually_matched_product_ids", mode="before")
    @classmethod
    def clean_visually_matched_ids(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [int(v) for v in value if isinstance(v, (int, str)) and str(v).isdigit() and int(v) > 0]
        return value

    @field_validator("occasion", "governorate_name", "district_name", mode="before")
    @classmethod
    def strip_optional_names(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("preferences", mode="before")
    @classmethod
    def clean_extracted_preferences(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return value

    @field_validator("locked_product_ids", "excluded_product_ids", mode="before")
    @classmethod
    def default_extracted_lists(cls, value: object) -> object:
        return [] if value is None else value

    @field_validator("single_store_preferred", mode="before")
    @classmethod
    def default_extracted_single_store(cls, value: object) -> object:
        return False if value is None else value

    @field_validator("price_mode", mode="before")
    @classmethod
    def default_extracted_price_mode(cls, value: object) -> object:
        return "balanced" if value is None else value


class BudgetOption(BaseModel):
    """خيار ميزانية مقترح محسوب من أسعار مرشحي الكتالوج الحقيقيين."""

    tier: Literal["economic", "balanced", "complete"]
    label: str
    budget: Decimal = Field(ge=0)
    currency: Literal["SAR", "YER"]
    estimated_items_count: int = Field(ge=1)
    prompt: str


class CoordinatorChatRequest(BaseModel):
    """طلب المحادثة التفاعلية والتنسيق الكامل عبر المنسق الذكي."""

    message: str = Field(default="", max_length=4000)
    history: list[ConversationMessage] = Field(default_factory=list, max_length=20)
    context: ChatAccumulatedContext | None = None
    active_categories: list[ActiveCategoryInput] = Field(default_factory=list)
    candidates: list[PlannerCandidate] = Field(default_factory=list)
    image_base64: str | None = None
    image_mime_type: str | None = None
    visually_matched_product_ids: list[int] = Field(default_factory=list)
    guest_count: int | None = Field(default=None, ge=1, le=5000)
    platform_snapshot: dict | None = None
    voice_mode: bool = False

    @field_validator("message", mode="before")
    @classmethod
    def strip_chat_message(cls, value: object) -> object:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value

    @field_validator("image_base64", "image_mime_type", mode="before")
    @classmethod
    def strip_optional_image_fields(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("visually_matched_product_ids", mode="before")
    @classmethod
    def clean_chat_visually_matched_ids(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, list):
            return [int(v) for v in value if isinstance(v, (int, str)) and str(v).isdigit() and int(v) > 0]
        return value

    @model_validator(mode="after")
    def validate_message_and_image(self) -> "CoordinatorChatRequest":
        if self.image_base64 is None:
            if not self.message:
                raise ValueError("message is required when image_base64 is not provided")
            return self

        raw_b64 = self.image_base64
        detected_mime = _normalize_image_mime(self.image_mime_type)
        data_match = _DATA_URL_IMAGE_RE.match(raw_b64)
        if data_match:
            url_mime = _normalize_image_mime(data_match.group(1))
            raw_b64 = data_match.group(2).strip()
            detected_mime = detected_mime or url_mime

        if detected_mime is None:
            detected_mime = "image/jpeg"
        if detected_mime not in SUPPORTED_IMAGE_MIME_TYPES:
            raise ValueError("unsupported image mime type")

        compact_b64 = "".join(raw_b64.split())
        try:
            decoded = base64.b64decode(compact_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("invalid base64 image payload") from exc

        if not decoded or len(decoded) > MAX_IMAGE_BYTES:
            raise ValueError("image payload is empty or exceeds size limit")

        self.image_base64 = compact_b64
        self.image_mime_type = detected_mime
        if not self.message:
            self.message = "نسّق لي ما يناسب هذه الصورة"
        return self


class CoordinatorChatResponse(BaseModel):
    """استجابة المحادثة الطبيعية والتنسيق التلقائي للباقة."""

    action: Literal["chat", "plan"]
    reply: str
    extracted_context: ChatExtractedContext
    plan: CoordinatorPlanResponse | None = None
    suggested_replies: list[str] = Field(default_factory=list, max_length=4)
    budget_options: list[BudgetOption] = Field(default_factory=list)
    matched_product_ids: list[int] = Field(default_factory=list)
    image_match_mode: Literal["exact", "similar", "none"] = "none"
    source: Literal["gemini", "fallback"] = "gemini"


class CoordinatorTranscribeResponse(BaseModel):
    """استجابة تفريغ التسجيل الصوتي إلى نص عربي."""

    text: str
    source: Literal["gemini"] = "gemini"


class CoordinatorSpeakRequest(BaseModel):
    """طلب تحويل رد المنسق العربي إلى ملف صوتي واضح."""

    text: str = Field(min_length=1, max_length=4000)
    voice: str | None = Field(default=None, max_length=64)

    @field_validator("text", "voice", mode="before")
    @classmethod
    def strip_speak_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def require_non_empty_text(self) -> "CoordinatorSpeakRequest":
        if not self.text:
            raise ValueError("text is required")
        if self.voice == "":
            self.voice = None
        return self
