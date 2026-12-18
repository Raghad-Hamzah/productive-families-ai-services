"""نماذج التحقق لطلبات واستجابات المنسق الذكي."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ConversationMessage(BaseModel):
    """رسالة تاريخ محادثة موثوقة الدور ومحدودة الطول."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content", mode="before")
    @classmethod
    def strip_content(cls, value: object) -> object:
        """تنظيف المسافات الطرفية قبل تطبيق قيود الطول."""
        return value.strip() if isinstance(value, str) else value


class CandidateProduct(BaseModel):
    """منتج مرشح حقيقي يرسله Backend للبحث أو التوصية."""

    product_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=300)
    price: Decimal | None = Field(default=None, ge=0)
    currency: Literal["SAR", "YER"] | None = None
    category_name: str | None = None
    store_name: str | None = None
    governorate_name: str | None = None
    district_name: str | None = None
    has_active_offer: bool = False
    offer_price: Decimal | None = Field(default=None, ge=0)
    url: str | None = None

    @field_validator(
        "name",
        "category_name",
        "store_name",
        "governorate_name",
        "district_name",
        mode="before",
    )
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        """تنظيف الحقول النصية دون تحويل الأنواع تلقائيًا."""
        return value.strip() if isinstance(value, str) else value


class CoordinatorRequest(BaseModel):
    """رسالة المستخدم وبيانات الجلسة والمرشحات المرسلة من Backend."""

    message: str = Field(min_length=1, max_length=4000)
    session_id: int | None = Field(default=None, gt=0)
    history: list[ConversationMessage] = Field(default_factory=list, max_length=10)
    candidate_products: list[CandidateProduct] = Field(default_factory=list)
    subscription_active: bool = True
    subscription_status: str | None = None

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, value: object) -> object:
        """تطبيق حد الطول على الرسالة بعد إزالة المسافات الطرفية."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("subscription_status", mode="before")
    @classmethod
    def strip_subscription_status(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ExtractedEntities(BaseModel):
    """البيانات التي يحاول المنسق استخراجها من رسالة المستخدم."""

    occasion: str | None = None
    product_type: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    currency: Literal["SAR", "YER"] | None = None
    governorate: str | None = None
    district: str | None = None
    preferences: list[str] = Field(default_factory=list)
    recipient: str | None = None


class ProductReference(BaseModel):
    """مرجع منتج حقيقي؛ القيم التجارية مصدرها Backend."""

    product_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    price: Decimal | None = Field(default=None, ge=0)
    currency: Literal["SAR", "YER"] | None = None
    store_name: str | None = None
    url: str | None = None


class CoordinatorResponse(BaseModel):
    """استجابة المنسق الذكي."""

    reply: str
    needs_clarification: bool
    clarification_question: str | None = None
    entities: ExtractedEntities
    products: list[ProductReference] = Field(default_factory=list)
    ready_for_search: bool = False
    subscription_required: bool = False
    source: Literal["llm", "fallback"] = "fallback"
