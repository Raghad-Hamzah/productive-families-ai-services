"""نماذج التحقق لطلبات واستجابات المنسق الذكي."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class CoordinatorRequest(BaseModel):
    """رسالة المستخدم والبيانات الاختيارية للجلسة."""

    message: str = Field(min_length=1, max_length=4000)
    session_id: int | None = Field(default=None, gt=0)
    subscription_active: bool = True


class ExtractedEntities(BaseModel):
    """البيانات التي يحاول المنسق استخراجها من رسالة المستخدم."""

    occasion: str | None = None
    product_type: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    governorate: str | None = None
    district: str | None = None
    preferences: list[str] = Field(default_factory=list)
    recipient: str | None = None


class ProductReference(BaseModel):
    """مرجع منتج حقيقي قادم من Backend."""

    product_id: int = Field(gt=0)
    name: str = Field(min_length=1)
    url: str | None = None


class CoordinatorResponse(BaseModel):
    """استجابة المنسق الذكي."""

    reply: str
    needs_clarification: bool
    clarification_question: str | None = None
    entities: ExtractedEntities
    products: list[ProductReference] = Field(default_factory=list)
    source: Literal["llm", "fallback"] = "fallback"
