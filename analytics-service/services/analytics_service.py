"""منطق التحليلات والتوصيات المبني على مؤشرات Backend."""

from __future__ import annotations

from schemas.analytics import (
    MerchantInsightsRequest,
    MerchantInsightsResponse,
    Recommendation,
)


class AnalyticsService:
    """توليد ملخصات وتوصيات من مؤشرات موثوقة فقط."""

    def generate_insights(
        self,
        request: MerchantInsightsRequest,
    ) -> MerchantInsightsResponse:
        """إنتاج توصيات دون اختراع أرقام أو بيانات."""
        metrics = request.metrics
        recommendations: list[Recommendation] = []

        if metrics.low_demand_products:
            recommendations.append(
                Recommendation(
                    title="تحسين المنتجات قليلة الطلب",
                    recommendation="راجعي عرض المنتجات قليلة الطلب أو حسّني وصفها وصورها.",
                    reason="توجد منتجات مصنفة من Backend على أنها قليلة الطلب.",
                    priority="medium",
                    based_on_metrics=["low_demand_products"],
                )
            )

        if metrics.rejected_orders > 0:
            recommendations.append(
                Recommendation(
                    title="مراجعة الطلبات المرفوضة",
                    recommendation="راجعي أسباب رفض الطلبات وحاولي تقليل حالات الرفض.",
                    reason="تم استلام عدد من الطلبات المرفوضة من Backend.",
                    priority="high",
                    based_on_metrics=["rejected_orders"],
                )
            )

        if metrics.active_products == 0:
            recommendations.append(
                Recommendation(
                    title="إضافة منتجات نشطة",
                    recommendation="أضيفي منتجات نشطة حتى يظهر المتجر بمحتوى قابل للتصفح.",
                    reason="عدد المنتجات النشطة المستلم من Backend يساوي صفرًا.",
                    priority="high",
                    based_on_metrics=["active_products"],
                )
            )

        if not recommendations:
            recommendations.append(
                Recommendation(
                    title="الحفاظ على الأداء",
                    recommendation="استمري في متابعة مؤشرات المتجر وتحديث المنتجات والعروض.",
                    reason="لم تصل مؤشرات تستدعي توصية محددة وفق القواعد الحالية.",
                    priority="low",
                    based_on_metrics=[
                        "active_products",
                        "total_orders",
                        "completed_orders",
                    ],
                )
            )

        summary = (
            "تم إنشاء هذا الملخص من مؤشرات حقيقية أرسلها Backend "
            "دون إضافة أرقام أو بيانات غير موجودة."
        )

        return MerchantInsightsResponse(
            store_id=request.store_id,
            summary=summary,
            recommendations=recommendations,
            based_on_metrics=metrics,
        )


_analytics_service = AnalyticsService()


def get_analytics_service() -> AnalyticsService:
    """إرجاع خدمة التحليلات المشتركة."""
    return _analytics_service
