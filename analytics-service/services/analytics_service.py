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

        if metrics.top_products:
            recommendations.append(
                Recommendation(
                    title="تعزيز المنتجات الأكثر طلبًا",
                    recommendation="استثمري المنتجات الأكثر طلبًا في العروض أو الحملات.",
                    reason="تتضمن المؤشرات قائمة المنتجات الأكثر طلبًا.",
                    priority="medium",
                    based_on_metrics=["top_products"],
                )
            )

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

        if (
            metrics.total_orders > 0
            and metrics.rejected_orders * 5 >= metrics.total_orders
        ):
            recommendations.append(
                Recommendation(
                    title="ارتفاع نسبة الطلبات المرفوضة",
                    recommendation=(
                        "راجعي أسباب رفض الطلبات وتأكدي من دقة توفر المنتجات "
                        "وأوقات التجهيز لتقليل نسبة الرفض."
                    ),
                    reason=(
                        "بلغت نسبة الطلبات المرفوضة 20% أو أكثر من إجمالي "
                        "الطلبات المستلمة من Backend."
                    ),
                    priority="high",
                    based_on_metrics=["rejected_orders", "total_orders"],
                )
            )
        elif metrics.rejected_orders > 0:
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

        if metrics.active_products > 0 and metrics.active_offers == 0:
            recommendations.append(
                Recommendation(
                    title="الاستفادة من العروض",
                    recommendation="فكّري في إضافة عروض مناسبة للمنتجات النشطة.",
                    reason="توجد منتجات نشطة مع عدم وجود عروض نشطة.",
                    priority="medium",
                    based_on_metrics=["active_products", "active_offers"],
                )
            )

        if metrics.participating_campaigns == 0:
            recommendations.append(
                Recommendation(
                    title="المشاركة في الحملات",
                    recommendation="تابعي الحملات الموسمية وادرسي مشاركة منتجاتك فيها.",
                    reason="لا توجد حملات مسجلة للمتجر في المؤشرات المرسلة.",
                    priority="medium",
                    based_on_metrics=["participating_campaigns"],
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
            f"ملخص المتجر من مؤشرات Backend الحقيقية: "
            f"{metrics.active_products} منتج نشط، "
            f"{metrics.total_orders} إجمالي الطلبات "
            f"({metrics.completed_orders} مكتمل، {metrics.rejected_orders} مرفوض)، "
            f"إجمالي المبيعات بالريال السعودي: {metrics.total_order_value_sar} SAR، "
            f"وبالريال اليمني: {metrics.total_order_value_yer} YER، "
            f"دون جمع العملتين أو إضافة أرقام غير مُرسلة."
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
