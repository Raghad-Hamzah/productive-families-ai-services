"""نماذج التحقق لعقود تخطيط باقات المناسبات واستبدال العناصر (Phase 1)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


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
