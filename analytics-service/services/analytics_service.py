"""منطق التحليلات والتوصيات التشخيصية للتاجر والإدارة بصيغة إشعارات عملية موجزة."""

from __future__ import annotations

from schemas.analytics import (
    MerchantInsightsRequest,
    MerchantInsightsResponse,
    PlatformInsightsResponse,
    PlatformMetricsRequest,
    Recommendation,
)
from services.gemini_summary import refine_analytics_with_gemini


def _short_label(value: str, *, max_words: int = 3, fallback: str = "المنتج") -> str:
    words = str(value or "").strip().split()
    return " ".join(words[:max_words]) or fallback


class AnalyticsService:
    """توليد ملخص موجز وإشعارات تشخيصية عملية دون اختراع أرقام أو عبارات مبيعات وهمية."""

    def generate_insights(
        self,
        request: MerchantInsightsRequest,
    ) -> MerchantInsightsResponse:
        """إنتاج إشعارات متجر قصيرة مبنية على الطلبات والإعجابات والمتابعات والعروض والمنتجات."""
        metrics = request.metrics
        recommendations: list[Recommendation] = []
        grounded_numbers: list[str] = []

        if metrics.top_products:
            top_count = len(metrics.top_products)
            grounded_numbers.append(str(top_count))
            top_name = _short_label(metrics.top_products[0].product_name, max_words=3)
            recommendations.append(
                Recommendation(
                    title="استثمار المنتجات الأكثر طلبًا",
                    recommendation=f"أبرز {top_name} في العروض وتأكد من وفرة مخزونه.",
                    reason=f"{top_count} منتجات تحقق أعلى معدل طلب.",
                    priority="medium",
                    based_on_metrics=["top_products"],
                    icon_key="growth",
                    action_label="إدارة المنتجات",
                )
            )

        if metrics.low_demand_products:
            low_count = len(metrics.low_demand_products)
            grounded_numbers.append(str(low_count))
            low_name = _short_label(metrics.low_demand_products[0].product_name, max_words=3)
            recommendations.append(
                Recommendation(
                    title="منتجات بدون طلبات كافية",
                    recommendation=f"حسّن صور {low_name} أو أضف له عرضًا.",
                    reason=f"{low_count} منتجات مسجلة بانخفاض الطلب.",
                    priority="medium",
                    based_on_metrics=["low_demand_products"],
                    icon_key="offer",
                    action_label="إضافة عرض",
                )
            )

        if (
            metrics.total_orders > 0
            and metrics.rejected_orders * 5 >= metrics.total_orders
        ):
            rejection_pct = int(
                (metrics.rejected_orders * 100) // metrics.total_orders
            )
            grounded_numbers.append(str(rejection_pct))
            recommendations.append(
                Recommendation(
                    title="ارتفاع الطلبات المرفوضة",
                    recommendation="راجع أسباب رفض الطلبات وتحقق من توفر المنتجات.",
                    reason=f"{metrics.rejected_orders} طلبات مرفوضة من {metrics.total_orders}",
                    priority="high",
                    based_on_metrics=["rejected_orders", "total_orders"],
                    icon_key="alert",
                    action_label="مراجعة الطلبات",
                )
            )
        elif metrics.rejected_orders > 0:
            reason_text = (
                f"{metrics.rejected_orders} طلبات مرفوضة من {metrics.total_orders}"
                if metrics.total_orders > 0
                else f"{metrics.rejected_orders} طلبات مرفوضة"
            )
            recommendations.append(
                Recommendation(
                    title="تنبيه طلبات مرفوضة",
                    recommendation="راجع أسباب الرفض لتقليل إلغاء طلبات العملاء.",
                    reason=reason_text,
                    priority="high",
                    based_on_metrics=["rejected_orders"],
                    icon_key="alert",
                    action_label="مراجعة الطلبات",
                )
            )

        if metrics.active_products == 0:
            recommendations.append(
                Recommendation(
                    title="لا توجد منتجات نشطة",
                    recommendation="أضف منتجات نشطة الآن ليظهر متجرك للعملاء.",
                    reason="عدد المنتجات النشطة حاليًا صفر.",
                    priority="high",
                    based_on_metrics=["active_products"],
                    icon_key="stock",
                    action_label="إضافة منتج",
                )
            )

        if metrics.active_products > 0 and metrics.active_offers == 0:
            recommendations.append(
                Recommendation(
                    title="المتجر بدون عروض نشطة",
                    recommendation="أضف عرضًا لمنتج واحد على الأقل لتحفيز الطلبات.",
                    reason=f"{metrics.active_products} منتجات نشطة دون عروض.",
                    priority="medium",
                    based_on_metrics=["active_products", "active_offers"],
                    icon_key="offer",
                    action_label="إضافة عرض",
                )
            )

        if metrics.participating_campaigns == 0:
            recommendations.append(
                Recommendation(
                    title="المشاركة في حملات المناسبات الخاصة والمواسم",
                    recommendation="انضم إلى حملات المناسبات الخاصة والمواسم لزيادة ظهور متجرك.",
                    reason="لا توجد مشاركة في حملات المناسبات الخاصة والمواسم.",
                    priority="medium",
                    based_on_metrics=["participating_campaigns"],
                    icon_key="campaign",
                    action_label="تصفح الحملات",
                )
            )

        if metrics.top_liked_products:
            unconverted_liked = [
                p
                for p in metrics.top_liked_products
                if p.likes_count > 0
                and (p.has_active_offer is False or p.orders_count == 0)
            ]
            if unconverted_liked:
                top_liked = unconverted_liked[0]
                liked_name = _short_label(top_liked.product_name, max_words=3)
                recommendations.append(
                    Recommendation(
                        title="تحويل الإعجابات إلى طلبات",
                        recommendation=f"أضف عرضًا لمنتج {liked_name} لتحفيز الشراء.",
                        reason=f"{top_liked.likes_count} إعجابًا بدون عرض أو طلب.",
                        priority="high" if metrics.active_offers == 0 else "medium",
                        based_on_metrics=["top_liked_products", "active_offers"],
                        icon_key="offer",
                        action_label="إضافة عرض",
                    )
                )
        elif metrics.total_likes >= 10 and metrics.total_orders == 0:
            recommendations.append(
                Recommendation(
                    title="إعجابات مرتفعة بدون طلبات",
                    recommendation="فعّل عروضًا ترحيبية لتحويل التفاعل إلى طلبات.",
                    reason=f"{metrics.total_likes} إعجابًا مقابل 0 طلبات.",
                    priority="high",
                    based_on_metrics=["total_likes", "total_orders"],
                    icon_key="offer",
                    action_label="إضافة عرض",
                )
            )

        if metrics.products_by_category:
            active_cats = [c for c in metrics.products_by_category if c.products_count > 0]
            if len(active_cats) == 1 and metrics.active_products >= 3:
                only_cat = _short_label(active_cats[0].category_name, max_words=3)
                recommendations.append(
                    Recommendation(
                        title="تنويع تصنيفات منتجات المتجر",
                        recommendation=f"أضف أصنافًا جديدة بجانب {only_cat} لتوسيع الاختيارات.",
                        reason="كل المنتجات النشطة في تصنيف واحد.",
                        priority="low",
                        based_on_metrics=["products_by_category", "active_products"],
                        icon_key="growth",
                        action_label="إضافة منتج",
                    )
                )

        if metrics.followers_count >= 5 and (
            metrics.active_offers == 0 or metrics.participating_campaigns == 0
        ):
            recommendations.append(
                Recommendation(
                    title="تنشيط تفاعل متابعي المتجر",
                    recommendation="أطلق عرضًا أو شارك في حملات المناسبات الخاصة والمواسم.",
                    reason=f"{metrics.followers_count} متابعًا دون عروض أو حملات.",
                    priority="medium",
                    based_on_metrics=["followers_count", "active_offers", "participating_campaigns"],
                    icon_key="campaign",
                    action_label="إضافة عرض",
                )
            )

        if not recommendations:
            recommendations.append(
                Recommendation(
                    title="أداء المتجر مستقر وجيد",
                    recommendation="واصل تحديث المنتجات والعروض للحفاظ على التفاعل.",
                    reason=f"{metrics.active_products} منتجًا و{metrics.total_orders} طلبًا بمؤشرات مستقرة.",
                    priority="low",
                    based_on_metrics=[
                        "active_products",
                        "total_orders",
                        "completed_orders",
                    ],
                    icon_key="growth",
                    action_label="متابعة المتجر",
                )
            )

        fallback_summary = (
            f"{metrics.active_products} منتجات نشطة، "
            f"{metrics.total_orders} طلبًا ({metrics.completed_orders} مكتمل، {metrics.rejected_orders} مرفوض)، "
            f"{metrics.followers_count} متابع، و{metrics.total_likes} إعجاب."
        )

        gemini_metrics = metrics.model_dump(
            mode="json",
            exclude={
                "total_order_value_sar",
                "total_order_value_yer",
                "category_avg_price_sar",
                "category_avg_price_yer",
                "store_avg_price_sar",
                "store_avg_price_yer",
            },
        )
        llm_result = refine_analytics_with_gemini(
            scope="merchant",
            metrics_payload=gemini_metrics,
            fallback_summary=fallback_summary,
            fallback_recommendations=recommendations,
            grounded_extra=" ".join(grounded_numbers),
        )
        if llm_result is not None:
            final_summary, final_recommendations = llm_result
            source = "gemini"
        else:
            final_summary = fallback_summary
            final_recommendations = recommendations
            source = "fallback"

        return MerchantInsightsResponse(
            store_id=request.store_id,
            summary=final_summary,
            recommendations=final_recommendations,
            based_on_metrics=metrics,
            source=source,
        )

    def generate_platform_insights(
        self,
        request: PlatformMetricsRequest,
    ) -> PlatformInsightsResponse:
        """توليد تحليلات إدارية موجزة بصيغة إشعارات عملية على مستوى المنصة."""
        recommendations: list[Recommendation] = []
        grounded_numbers: list[str] = []

        if request.pending_stores > 0:
            pending_ratio = (
                int((request.pending_stores * 100) // request.total_stores)
                if request.total_stores > 0
                else 100
            )
            grounded_numbers.append(str(pending_ratio))
            is_urgent = request.pending_stores >= 3 or pending_ratio >= 20
            recommendations.append(
                Recommendation(
                    title="اعتماد المتاجر قيد المراجعة",
                    recommendation="راجع ملفات المتاجر المعلقة واعتمد المؤهلة منها سريعًا.",
                    reason=f"{request.pending_stores} متاجر معلقة من {request.total_stores}.",
                    priority="high" if is_urgent else "medium",
                    based_on_metrics=["pending_stores", "total_stores"],
                    icon_key="alert",
                    action_label="مراجعة المتاجر",
                )
            )

        if request.approved_stores > 0 and request.active_offers < request.approved_stores:
            recommendations.append(
                Recommendation(
                    title="ضعف تغطية العروض بالمنصة",
                    recommendation="حفّز المتاجر المعتمدة على العروض وحملات المناسبات الخاصة والمواسم.",
                    reason=f"{request.active_offers} عروض مقابل {request.approved_stores} متجرًا.",
                    priority="medium",
                    based_on_metrics=["active_offers", "approved_stores"],
                    icon_key="offer",
                    action_label="إدارة العروض",
                )
            )

        if request.top_governorates:
            ordered_govs = sorted(
                request.top_governorates,
                key=lambda g: (g.stores_count, g.orders_count, g.products_count),
                reverse=True,
            )
            top_gov = ordered_govs[0]
            total_gov_stores = sum(g.stores_count for g in ordered_govs)
            if total_gov_stores > 0:
                share_pct = int((top_gov.stores_count * 100) // total_gov_stores)
                grounded_numbers.append(str(share_pct))
                if len(ordered_govs) >= 2 and share_pct >= 60:
                    lowest_gov = ordered_govs[-1]
                    lowest_name = _short_label(lowest_gov.governorate_name, max_words=2)
                    top_gov_name = _short_label(top_gov.governorate_name, max_words=2)
                    recommendations.append(
                        Recommendation(
                            title="تركّز المتاجر في محافظة واحدة",
                            recommendation=f"ادعم استقطاب متاجر جديدة في {lowest_name}.",
                            reason=f"{top_gov_name} تستحوذ على {share_pct}% من المتاجر.",
                            priority="medium",
                            based_on_metrics=["top_governorates"],
                            icon_key="growth",
                            action_label="عرض المحافظات",
                        )
                    )
                else:
                    top_gov_name = _short_label(top_gov.governorate_name, max_words=2)
                    recommendations.append(
                        Recommendation(
                            title="نشاط ملحوظ في المحافظات",
                            recommendation=f"تابع توفر المنتجات وتغطية الطلبات في {top_gov_name}.",
                            reason=f"{top_gov.stores_count} متاجر و{top_gov.orders_count} طلبًا.",
                            priority="low",
                            based_on_metrics=["top_governorates"],
                            icon_key="growth",
                            action_label="عرض المحافظات",
                        )
                    )

        if request.top_categories:
            ordered_cats = sorted(
                request.top_categories,
                key=lambda c: (c.orders_count, c.likes_count, c.products_count),
                reverse=True,
            )
            top_cat = ordered_cats[0]
            top_cat_name = _short_label(top_cat.category_name, max_words=3)
            recommendations.append(
                Recommendation(
                    title="استثمار التصنيف الأعلى تفاعلًا",
                    recommendation=f"أبرز تصنيف {top_cat_name} في الواجهة والحملات.",
                    reason=f"{top_cat.orders_count} طلبًا و{top_cat.likes_count} إعجابًا.",
                    priority="medium",
                    based_on_metrics=["top_categories"],
                    icon_key="campaign",
                    action_label="إدارة التصنيفات",
                )
            )

        if request.coordinator_sessions_count > 0:
            recommendations.append(
                Recommendation(
                    title="جاهزية المنتجات للمنسق الذكي",
                    recommendation="تأكد من اكتمال أوصاف وصور المنتجات لدعم المنسق.",
                    reason=f"{request.coordinator_sessions_count} جلسة منسق ذكي مسجلة.",
                    priority="low",
                    based_on_metrics=["coordinator_sessions_count"],
                    icon_key="growth",
                    action_label="مراجعة المنتجات",
                )
            )

        if not recommendations:
            recommendations.append(
                Recommendation(
                    title="مؤشرات المنصة مستقرة حاليًا",
                    recommendation="واصل متابعة المتاجر والطلبات وحملات المناسبات الخاصة والمواسم.",
                    reason=f"{request.approved_stores} متجرًا و{request.total_products} منتجًا نشطًا.",
                    priority="low",
                    based_on_metrics=[
                        "total_stores",
                        "approved_stores",
                        "total_products",
                    ],
                    icon_key="growth",
                    action_label="لوحة المتابعة",
                )
            )

        fallback_summary = (
            f"{request.total_stores} متجرًا ({request.approved_stores} معتمد، {request.pending_stores} معلق)، "
            f"{request.total_products} منتجًا، {request.active_offers} عرضًا، و{request.total_likes} إعجاب."
        )

        llm_result = refine_analytics_with_gemini(
            scope="platform",
            metrics_payload=request.model_dump(mode="json"),
            fallback_summary=fallback_summary,
            fallback_recommendations=recommendations,
            grounded_extra=" ".join(grounded_numbers),
        )
        if llm_result is not None:
            final_summary, final_recommendations = llm_result
            source = "gemini"
        else:
            final_summary = fallback_summary
            final_recommendations = recommendations
            source = "fallback"

        return PlatformInsightsResponse(
            summary=final_summary,
            recommendations=final_recommendations,
            based_on_metrics=request,
            source=source,
        )


_analytics_service = AnalyticsService()


def get_analytics_service() -> AnalyticsService:
    """إرجاع خدمة التحليلات المشتركة."""
    return _analytics_service
