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


class Recommendation(BaseModel):
    """توصية مبنية على مؤشرات مستلمة فقط."""

    title: str
    recommendation: str
    reason: str
    priority: Literal["low", "medium", "high"]
    based_on_metrics: list[str] = Field(min_length=1)


class MerchantInsightsResponse(BaseModel):
    """استجابة التحليلات والتوصيات."""

    store_id: int
    summary: str
    recommendations: list[Recommendation]
    based_on_metrics: MerchantMetrics
