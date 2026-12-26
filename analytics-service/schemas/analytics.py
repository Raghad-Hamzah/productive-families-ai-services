"""نماذج التحقق لطلبات التحليلات والتوصيات."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ProductMetric(BaseModel):
    """مؤشر منتج محسوب مسبقًا من Backend."""

    product_id: int = Field(gt=0)
    product_name: str = Field(min_length=1, max_length=200)
    orders_count: int = Field(default=0, ge=0)
    likes_count: int = Field(default=0, ge=0)
    has_active_offer: bool | None = None
    price_sar: Decimal | None = Field(default=None, ge=0)
    price_yer: Decimal | None = Field(default=None, ge=0)


class CategoryProductCount(BaseModel):
    """توزيع المنتجات والأسعار حسب التصنيف."""

    category_name: str = Field(min_length=1, max_length=150)
    products_count: int = Field(default=0, ge=0)
    avg_price_sar: Decimal | None = Field(default=None, ge=0)
    avg_price_yer: Decimal | None = Field(default=None, ge=0)


class MerchantMetrics(BaseModel):
    """مؤشرات حقيقية محسوبة من Backend."""

    active_products: int = Field(default=0, ge=0)
    total_orders: int = Field(default=0, ge=0)
    completed_orders: int = Field(default=0, ge=0)
    rejected_orders: int = Field(default=0, ge=0)
    total_order_value_sar: Decimal = Field(default=Decimal("0"), ge=0)
    total_order_value_yer: Decimal = Field(default=Decimal("0"), ge=0)
    top_products: list[ProductMetric] = Field(default_factory=list)
    active_offers: int = Field(default=0, ge=0)
    low_demand_products: list[ProductMetric] = Field(default_factory=list)
    participating_campaigns: int = Field(default=0, ge=0)
    followers_count: int = Field(default=0, ge=0)
    total_likes: int = Field(default=0, ge=0)
    top_liked_products: list[ProductMetric] = Field(default_factory=list)
    products_by_category: list[CategoryProductCount] = Field(default_factory=list)
    category_avg_price_sar: Decimal | None = Field(default=None, ge=0)
    category_avg_price_yer: Decimal | None = Field(default=None, ge=0)
    store_avg_price_sar: Decimal | None = Field(default=None, ge=0)
    store_avg_price_yer: Decimal | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_order_counts(self) -> "MerchantMetrics":
        """Reject order counts that exceed the backend total."""
        if self.completed_orders + self.rejected_orders > self.total_orders:
            raise ValueError(
                "completed_orders and rejected_orders cannot exceed total_orders"
            )
        return self


class MerchantInsightsRequest(BaseModel):
    """طلب مؤشرات متجر من Backend."""

    store_id: int = Field(gt=0)
    metrics: MerchantMetrics


IconKey = Literal["alert", "offer", "stock", "growth", "campaign"]


class Recommendation(BaseModel):
    """توصية بصيغة إشعار عملي موجز مبني على مؤشرات مستلمة فقط."""

    title: str
    recommendation: str
    reason: str
    priority: Literal["low", "medium", "high"]
    based_on_metrics: list[str] = Field(min_length=1)
    icon_key: IconKey = "growth"
    action_label: str | None = Field(default=None, max_length=40)


class MerchantInsightsResponse(BaseModel):
    """استجابة التحليلات والتوصيات."""

    store_id: int
    summary: str
    recommendations: list[Recommendation]
    based_on_metrics: MerchantMetrics
    source: Literal["gemini", "fallback"] = "fallback"


class GovernorateStat(BaseModel):
    """إحصائية محافظة من قاعدة بيانات المنصة."""

    governorate_name: str = Field(min_length=1, max_length=120)
    stores_count: int = Field(default=0, ge=0)
    orders_count: int = Field(default=0, ge=0)
    products_count: int = Field(default=0, ge=0)


class CategoryStat(BaseModel):
    """إحصائية تصنيف على مستوى المنصة."""

    category_name: str = Field(min_length=1, max_length=150)
    products_count: int = Field(default=0, ge=0)
    orders_count: int = Field(default=0, ge=0)
    likes_count: int = Field(default=0, ge=0)


class PlatformMetricsRequest(BaseModel):
    """مؤشرات الإدارة الشاملة للمنصة المرسلة من Backend."""

    total_stores: int = Field(default=0, ge=0)
    approved_stores: int = Field(default=0, ge=0)
    pending_stores: int = Field(default=0, ge=0)
    total_products: int = Field(default=0, ge=0)
    active_offers: int = Field(default=0, ge=0)
    total_likes: int = Field(default=0, ge=0)
    total_follows: int = Field(default=0, ge=0)
    coordinator_sessions_count: int = Field(default=0, ge=0)
    top_governorates: list[GovernorateStat] = Field(default_factory=list)
    top_categories: list[CategoryStat] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def unwrap_optional_metrics_wrapper(cls, value: object) -> object:
        if isinstance(value, dict) and isinstance(value.get("metrics"), dict):
            return value["metrics"]
        return value

    @model_validator(mode="after")
    def validate_store_counts(self) -> "PlatformMetricsRequest":
        if self.approved_stores + self.pending_stores > self.total_stores:
            raise ValueError(
                "approved_stores and pending_stores cannot exceed total_stores"
            )
        return self


class PlatformInsightsResponse(BaseModel):
    """استجابة التحليلات الإدارية الشاملة للمنصة."""

    summary: str
    recommendations: list[Recommendation]
    based_on_metrics: PlatformMetricsRequest
    source: Literal["gemini", "fallback"] = "fallback"
