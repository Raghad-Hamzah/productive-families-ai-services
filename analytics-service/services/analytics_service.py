"""منطق التحليلات والتوصيات التشخيصية للتاجر والإدارة المبني على مؤشرات Backend."""

from __future__ import annotations

from decimal import Decimal

from schemas.analytics import (
    MerchantInsightsRequest,
    MerchantInsightsResponse,
    PlatformInsightsResponse,
    PlatformMetricsRequest,
    Recommendation,
)
from services.gemini_summary import refine_analytics_with_gemini


class AnalyticsService:
    """توليد ملخصات وتوصيات تشخيصية للتاجر والمنصة دون اختراع أرقام أو دمج العملات."""

    def generate_insights(
        self,
        request: MerchantInsightsRequest,
    ) -> MerchantInsightsResponse:
        """إنتاج توصيات متجر تشخيصية مبنية على مؤشرات Backend الحقيقية."""
        metrics = request.metrics
        recommendations: list[Recommendation] = []
        grounded_numbers: list[str] = []

        if metrics.top_products:
            top_names = "، ".join(p.product_name for p in metrics.top_products[:3])
            recommendations.append(
                Recommendation(
                    title="تعزيز المنتجات الأكثر طلبًا",
                    recommendation=(
                        f"استثمري المنتجات الأكثر طلبًا ({top_names}) في العروض "
                        "أو الحملات الموسمية مع التأكد من وفرة مخزونها."
                    ),
                    reason="تتضمن المؤشرات قائمة المنتجات الأكثر طلبًا من Backend.",
                    priority="medium",
                    based_on_metrics=["top_products"],
                )
            )

        if metrics.low_demand_products:
            low_names = "، ".join(p.product_name for p in metrics.low_demand_products[:3])
            recommendations.append(
                Recommendation(
                    title="تحسين المنتجات قليلة الطلب",
                    recommendation=(
                        f"راجعي عرض المنتجات قليلة الطلب ({low_names}) أو حسّني "
                        "صورها وأوصافها وسعرها التنافسي."
                    ),
                    reason="توجد منتجات مصنفة من Backend على أنها قليلة الطلب.",
                    priority="medium",
                    based_on_metrics=["low_demand_products"],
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
                    title="ارتفاع نسبة الطلبات المرفوضة",
                    recommendation=(
                        "راجعي أسباب رفض الطلبات وتأكدي من دقة توفر المنتجات "
                        "وأوقات التجهيز لتقليل نسبة الرفض."
                    ),
                    reason=(
                        f"بلغت نسبة الطلبات المرفوضة {rejection_pct}% "
                        "(20% أو أكثر من إجمالي الطلبات المستلمة من Backend)."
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
                    recommendation="فكّري في إضافة عروض مناسبة للمنتجات النشطة لرفع التحويل.",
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

        # تشخيص المنتجات عالية الإعجاب التي تحتاج تحويلًا إلى مبيعات/عروض
        if metrics.top_liked_products:
            unconverted_liked = [
                p
                for p in metrics.top_liked_products
                if p.likes_count > 0
                and (p.has_active_offer is False or p.orders_count == 0)
            ]
            if unconverted_liked:
                liked_names = "، ".join(p.product_name for p in unconverted_liked[:3])
                recommendations.append(
                    Recommendation(
                        title="تحويل الإعجابات إلى طلبات عبر العروض",
                        recommendation=(
                            f"المنتجات الأعلى إعجابًا ({liked_names}) تجذب العملاء؛ "
                            "أضيفي لها عرضًا محدود المدة أو باقة ضيافة لتسريع الشراء."
                        ),
                        reason=(
                            "تسجّل قائمة top_liked_products إعجابات ملحوظة دون عرض نشط "
                            "أو بمبيعات صفرية مقارنةً باهتمام الزوار."
                        ),
                        priority="high" if metrics.active_offers == 0 else "medium",
                        based_on_metrics=["top_liked_products", "active_offers"],
                    )
                )
        elif metrics.total_likes >= 10 and metrics.total_orders == 0:
            recommendations.append(
                Recommendation(
                    title="تحويل التفاعل والإعجابات إلى مبيعات",
                    recommendation=(
                        "المتجر يحصد تفاعلًا جيدًا؛ فعّلي عروضًا افتتاحية ووضّحي "
                        "خيارات التجهيز والتوصيل لتحفيز أولى الطلبات."
                    ),
                    reason=(
                        f"وصلت الإعجابات إلى {metrics.total_likes} إعجاب مع 0 طلبات مكتملة."
                    ),
                    priority="high",
                    based_on_metrics=["total_likes", "total_orders"],
                )
            )

        # تشخيص تنوع التصنيفات
        if metrics.products_by_category:
            active_cats = [c for c in metrics.products_by_category if c.products_count > 0]
            if len(active_cats) == 1 and metrics.active_products >= 3:
                only_cat = active_cats[0].category_name
                recommendations.append(
                    Recommendation(
                        title="تنويع تصنيفات المتجر",
                        recommendation=(
                            f"تتركز منتجاتك حاليًا في تصنيف «{only_cat}»؛ أضيفي أصنافًا "
                            "مكمّلة (مثل الضيافة أو التغليف أو الهدايا) لظهور متكامل في المنسق الذكي."
                        ),
                        reason="جميع المنتجات النشطة متركزة في تصنيف واحد فقط وفق products_by_category.",
                        priority="low",
                        based_on_metrics=["products_by_category", "active_products"],
                    )
                )

        # تشخيص الأسعار مقارنة بمتوسط التصنيف (فصل SAR وYER تمامًا)
        if (
            metrics.category_avg_price_sar is not None
            and metrics.category_avg_price_sar > Decimal("0")
            and metrics.store_avg_price_sar is not None
            and metrics.store_avg_price_sar > metrics.category_avg_price_sar * Decimal("1.20")
        ):
            diff_sar = (metrics.store_avg_price_sar - metrics.category_avg_price_sar).quantize(
                Decimal("0.01")
            )
            grounded_numbers.append(str(diff_sar))
            recommendations.append(
                Recommendation(
                    title="مراجعة تسعير المنتجات بالريال السعودي (SAR)",
                    recommendation=(
                        f"متوسط أسعار متجرك ({metrics.store_avg_price_sar} SAR) أعلى من "
                        f"متوسط التصنيف ({metrics.category_avg_price_sar} SAR) بفارق {diff_sar} SAR؛ "
                        "يمكنك تقديم باقات اقتصادية أو خصم ترويجي بالريال السعودي."
                    ),
                    reason="يتجاوز متوسط سعر المتجر بالريال السعودي متوسط التصنيف بأكثر من 20%.",
                    priority="medium",
                    based_on_metrics=["store_avg_price_sar", "category_avg_price_sar"],
                )
            )

        if (
            metrics.category_avg_price_yer is not None
            and metrics.category_avg_price_yer > Decimal("0")
            and metrics.store_avg_price_yer is not None
            and metrics.store_avg_price_yer > metrics.category_avg_price_yer * Decimal("1.20")
        ):
            diff_yer = (metrics.store_avg_price_yer - metrics.category_avg_price_yer).quantize(
                Decimal("0.01")
            )
            grounded_numbers.append(str(diff_yer))
            recommendations.append(
                Recommendation(
                    title="مراجعة تسعير المنتجات بالريال اليمني (YER)",
                    recommendation=(
                        f"متوسط أسعار متجرك ({metrics.store_avg_price_yer} YER) أعلى من "
                        f"متوسط التصنيف ({metrics.category_avg_price_yer} YER) بفارق {diff_yer} YER؛ "
                        "جرّبي إضافة أحجام أصغر أو عروض موسمية بالريال اليمني."
                    ),
                    reason="يتجاوز متوسط سعر المتجر بالريال اليمني متوسط التصنيف بأكثر من 20%.",
                    priority="medium",
                    based_on_metrics=["store_avg_price_yer", "category_avg_price_yer"],
                )
            )

        # تشخيص استثمار المتابعين
        if metrics.followers_count >= 5 and (
            metrics.active_offers == 0 or metrics.participating_campaigns == 0
        ):
            recommendations.append(
                Recommendation(
                    title="استثمار قاعدة المتابعين",
                    recommendation=(
                        f"لديك {metrics.followers_count} متابعًا مهتمًا بمتجرك؛ أطلقي عرضًا "
                        "جديدًا أو شاركي في حملة موسمية لتحفيز عودتهم للشراء."
                    ),
                    reason="وجود متابعين فعليين يتزامن مع غياب عروض أو حملات موسمية نشطة.",
                    priority="medium",
                    based_on_metrics=["followers_count", "active_offers", "participating_campaigns"],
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

        engagement_part = ""
        if metrics.followers_count > 0 or metrics.total_likes > 0:
            engagement_part = (
                f"، المتابعون: {metrics.followers_count}، الإعجابات: {metrics.total_likes}"
            )

        fallback_summary = (
            f"ملخص المتجر من مؤشرات Backend الحقيقية: "
            f"{metrics.active_products} منتج نشط، "
            f"{metrics.total_orders} إجمالي الطلبات "
            f"({metrics.completed_orders} مكتمل، {metrics.rejected_orders} مرفوض)"
            f"{engagement_part}، "
            f"إجمالي المبيعات بالريال السعودي: {metrics.total_order_value_sar} SAR، "
            f"وبالريال اليمني: {metrics.total_order_value_yer} YER، "
            f"دون جمع العملتين أو إضافة أرقام غير مُرسلة."
        )

        llm_result = refine_analytics_with_gemini(
            scope="merchant",
            metrics_payload=metrics.model_dump(mode="json"),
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
        """توليد تحليلات وتوصيات إدارية شاملة على مستوى المنصة."""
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
                    title="مراجعة طلبات اعتماد المتاجر المعلّقة",
                    recommendation=(
                        f"يوجد حاليًا {request.pending_stores} متجرًا بانتظار المراجعة؛ "
                        "يُوصى بتسريع فحص ملفات الأسر الجديدة لزيادة تنوع المعروض."
                    ),
                    reason=(
                        f"تمثل المتاجر قيد المراجعة {pending_ratio}% من إجمالي المتاجر المسجلة "
                        f"({request.total_stores})."
                    ),
                    priority="high" if is_urgent else "medium",
                    based_on_metrics=["pending_stores", "total_stores"],
                )
            )

        if request.approved_stores > 0 and request.active_offers < request.approved_stores:
            recommendations.append(
                Recommendation(
                    title="توسيع تغطية العروض الموسمية",
                    recommendation=(
                        f"عدد العروض النشطة ({request.active_offers}) أقل من عدد المتاجر "
                        f"المعتمدة ({request.approved_stores})؛ شجّعوا الأسر عبر حملات المنصة "
                        "على طرح عروض باقات المناسبات."
                    ),
                    reason="انخفاض نسبة العروض النشطة مقارنة بعدد المتاجر المعتمدة.",
                    priority="medium",
                    based_on_metrics=["active_offers", "approved_stores"],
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
                    recommendations.append(
                        Recommendation(
                            title="توازن الانتشار الجغرافي بين المحافظات",
                            recommendation=(
                                f"تستحوذ محافظة «{top_gov.governorate_name}» على {share_pct}% من متاجر القائمة؛ "
                                f"ركّزوا حملات الاستقطاب القادمة على محافظات أقل تمثيلًا مثل «{lowest_gov.governorate_name}»."
                            ),
                            reason="تركّز جغرافي مرتفع للمتاجر في المحافظة الأعلى نشاطًا.",
                            priority="medium",
                            based_on_metrics=["top_governorates"],
                        )
                    )
                else:
                    recommendations.append(
                        Recommendation(
                            title="تعزيز سلاسل التوصيل في المحافظات النشطة",
                            recommendation=(
                                f"المحافظة الأعلى نشاطًا هي «{top_gov.governorate_name}» بـ {top_gov.stores_count} "
                                f"متاجر و{top_gov.orders_count} طلبًا؛ احرصوا على استقرار مخزونها وتنوع فئاتها."
                            ),
                            reason="تحليل التوزيع الجغرافي للمتاجر والطلبات عبر المحافظات.",
                            priority="low",
                            based_on_metrics=["top_governorates"],
                        )
                    )

        if request.top_categories:
            ordered_cats = sorted(
                request.top_categories,
                key=lambda c: (c.orders_count, c.likes_count, c.products_count),
                reverse=True,
            )
            top_cat = ordered_cats[0]
            recommendations.append(
                Recommendation(
                    title="استثمار التصنيفات الأعلى طلبًا وتفاعلًا",
                    recommendation=(
                        f"يتصدر تصنيف «{top_cat.category_name}» بـ {top_cat.orders_count} طلبًا "
                        f"و{top_cat.likes_count} إعجابًا؛ خصّصوا له واجهة موسمية وادعموا التصنيفات الأقل في المنسق الذكي."
                    ),
                    reason="تصدر واضح لأحد التصنيفات في الطلبات والإعجابات حسب top_categories.",
                    priority="medium",
                    based_on_metrics=["top_categories"],
                )
            )

        if request.coordinator_sessions_count > 0:
            recommendations.append(
                Recommendation(
                    title="تحسين جاهزية الكتالوج للمنسق الذكي",
                    recommendation=(
                        f"سجّل المنسق الذكي {request.coordinator_sessions_count} جلسة تنسيق؛ "
                        "تأكدوا من اكتمال أوصاف المنتجات وأسعارها وكمياتها لرفع دقة الباقات المقترحة."
                    ),
                    reason="نشاط فعلي في استخدام جلسات المنسق الذكي على مستوى المنصة.",
                    priority="low",
                    based_on_metrics=["coordinator_sessions_count"],
                )
            )

        if not recommendations:
            recommendations.append(
                Recommendation(
                    title="استقرار مؤشرات المنصة",
                    recommendation="استمروا في متابعة أداء المتاجر والطلبات والعروض دوريًا.",
                    reason="المؤشرات الحالية مستقرة ولا تظهر اختلالات عاجلة.",
                    priority="low",
                    based_on_metrics=[
                        "total_stores",
                        "approved_stores",
                        "total_products",
                    ],
                )
            )

        fallback_summary = (
            f"ملخص أداء المنصة الحقيقي: {request.total_stores} متجرًا إجمالًا "
            f"({request.approved_stores} معتمد، {request.pending_stores} قيد المراجعة)، "
            f"{request.total_products} منتجًا، {request.active_offers} عرضًا نشطًا، "
            f"{request.total_likes} إعجابًا، {request.total_follows} متابعة، "
            f"و{request.coordinator_sessions_count} جلسة للمنسق الذكي."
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
