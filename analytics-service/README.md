# Analytics Service

خدمة التحليلات والتوصيات لمنصة سوق الأسر المنتجة. تستقبل مؤشرات حقيقية محسوبة من Django Backend، ثم تعيد ملخصًا وتوصيات منظمة دون اختراع أرقام أو بيانات.

## التشغيل

تعمل الخدمة ضمن Docker Compose على المنفذ:

```text
5001
```

من مجلد المشروع:

```powershell
docker compose -f docker-compose.dev.yml up -d --build analytics
```

## المسارات

```text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
POST /api/v1/analytics/platform-insights
```

عند ضبط `AI_INTERNAL_TOKEN`، يتطلب مسارا `merchant-insights` و`platform-insights` تمرير الترويسة `X-Internal-Service-Key` وإلا يعيدان `401 unauthorized`، بينما يبقى مسار `/health` متاحًا لفحوص الجاهزية.

## فحص الصحة

يعيد المسار:

```text
GET /api/v1/analytics/health
```

حالة الخدمة ومحرك التحليلات المستخدم:

```json
{
  "healthy": true,
  "summary_engine": "deterministic-rules",
  "llm_model": null,
  "llm_ready": true,
  "active_llm_model": "gemini-flash-lite-latest"
}
```

## طلب Merchant Insights

يستقبل المسار مؤشرات المتجر القادمة من Backend:

```text
POST /api/v1/analytics/merchant-insights
```

مثال:

```json
{
  "store_id": 501,
  "metrics": {
    "active_products": 12,
    "total_orders": 40,
    "completed_orders": 32,
    "rejected_orders": 0,
    "top_products": [],
    "active_offers": 2,
    "low_demand_products": [],
    "participating_campaigns": 1
  }
}
```

تتحقق الخدمة من أن `store_id` والمؤشرات صالحة (وترفض القيم السالبة أو المتعارضة مثل `completed_orders + rejected_orders > total_orders`)، وتعيد `400 invalid_metrics` عند وجود بيانات غير صالحة، مع اعتبار حقلي المبيعات `total_order_value_sar` و`total_order_value_yer` اختياريين ومهملين في صياغة التوصيات.

## قواعد التوصيات الحالية (بطاقات إشعارات موجزة)

تُصاغ كل توصية كبطاقة إشعار قصيرة ومنظمة (`title`, `recommendation`, `reason`, `priority`, `based_on_metrics`, `icon_key`, `action_label`) تركّز على الطلبات والإكمال والإعجابات والمتابعات والعروض و«حملات المناسبات الخاصة والمواسم»:

- تعزيز المنتجات الأكثر طلبًا (`top_products`).
- تحسين المنتجات قليلة الطلب (`low_demand_products`).
- ارتفاع نسبة الطلبات المرفوضة (`rejected_orders / total_orders >= 20%` مع تخطي الحساب عند `total_orders == 0`)، ومراجعة الطلبات المرفوضة عندما `0 < rejected_orders` ونسبتها دون `20%`.
- عدم وجود منتجات نشطة (`active_products == 0`).
- الاستفادة من العروض عند وجود منتجات نشطة مع `active_offers == 0`.
- المشاركة في **حملات المناسبات الخاصة والمواسم** عند `participating_campaigns == 0`.
- تحويل المنتجات الأعلى إعجابًا بدون عروض أو طلبات (`top_liked_products`, `total_likes`).
- تنويع التصنيفات عند التركز في تصنيف واحد (`products_by_category`).
- استثمار قاعدة المتابعين (`followers_count`).
- توصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

## تحليلات الإدارة الشاملة (`POST /api/v1/analytics/platform-insights`)

يستقبل المسار مؤشرات المنصة الحقيقية من Backend (`total_stores`, `approved_stores`, `pending_stores`, `total_products`, `active_offers`, `total_likes`, `total_follows`, `coordinator_sessions_count`, `top_governorates`, `top_categories`) ويعيد ملخصًا موجزًا وتوصيات إشعارية مرتبة بالأولوية، مع إمكانية صياغتها عبر Gemini عند ضبط `GOOGLE_API_KEY` و`SUMMARY_MODEL_NAME` والتحقق الصارم من عدم اختلاق أي أرقام (`source: "gemini" | "fallback"`).

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml exec -T analytics pytest -v
```

تغطي الاختبارات (`33 passed`) الصحة، الحماية الداخلية، البيانات غير الصالحة والمتعارضة، بطاقات الإشعارات القصيرة مع `icon_key` و`action_label`، مسمى «حملات المناسبات الخاصة والمواسم»، تخطي القسمة على صفر واختيارية المبيعات، مسار الإدارة الشاملة `platform-insights`، والتحقق من الصياغة عبر Gemini دون اختلاق الأرقام.

## الإعدادات والأمان

تستخدم الخدمة ملف `.env.example` مرجعًا لإعدادات التشغيل، بما في ذلك `AI_INTERNAL_TOKEN` الاختياري (فارغ محليًا)، ولا يجب إضافة أي مفتاح أو ملف `.env` إلى Git.
