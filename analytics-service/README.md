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
    "total_order_value_sar": "0.00",
    "total_order_value_yer": "0.00",
    "top_products": [],
    "active_offers": 2,
    "low_demand_products": [],
    "participating_campaigns": 1
  }
}
```

تتحقق الخدمة من أن `store_id` والمؤشرات صالحة (وترفض القيم السالبة أو المتعارضة مثل `completed_orders + rejected_orders > total_orders`)، وتعيد `400 invalid_metrics` عند وجود بيانات غير صالحة.

## قواعد التوصيات الحالية

تستخدم الخدمة قواعد حتمية للحالات التالية:

- تعزيز المنتجات الأكثر طلبًا (`top_products`).
- تحسين المنتجات قليلة الطلب (`low_demand_products`).
- ارتفاع نسبة الطلبات المرفوضة (`rejected_orders / total_orders >= 20%` مع تخطي الحساب عند `total_orders == 0`)، ومراجعة الطلبات المرفوضة عندما `0 < rejected_orders` ونسبتها دون `20%`.
- عدم وجود منتجات نشطة (`active_products == 0`).
- الاستفادة من العروض عند وجود منتجات نشطة مع `active_offers == 0`.
- المشاركة في الحملات عند `participating_campaigns == 0`.
- تحويل المنتجات الأعلى إعجابًا بدون عروض أو طلبات (`top_liked_products`, `total_likes`).
- تنويع التصنيفات عند التركز في تصنيف واحد (`products_by_category`).
- مقارنة متوسط سعر المتجر بمتوسط التصنيف مع فصل `SAR` (`category_avg_price_sar`, `store_avg_price_sar`) عن `YER` (`category_avg_price_yer`, `store_avg_price_yer`).
- استثمار قاعدة المتابعين (`followers_count`).
- توصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

## تحليلات الإدارة الشاملة (`POST /api/v1/analytics/platform-insights`)

يستقبل المسار مؤشرات المنصة الحقيقية من Backend (`total_stores`, `approved_stores`, `pending_stores`, `total_products`, `active_offers`, `total_likes`, `total_follows`, `coordinator_sessions_count`, `top_governorates`, `top_categories`) ويعيد ملخصًا تشخيصيًا وتوصيات مرتبة بالأولوية، مع إمكانية صياغتها عبر Gemini عند ضبط `GOOGLE_API_KEY` و`SUMMARY_MODEL_NAME` والتحقق الصارم من عدم اختلاق أي أرقام (`source: "gemini" | "fallback"`).

تفصل الخدمة قيم `total_order_value_sar` و`total_order_value_yer` تمامًا في الملخص والاستجابة دون جمعهما أو تحويلهما، ولا تنشئ أرقامًا أو منتجات أو مبيعات غير موجودة في الطلب.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python analytics -m pytest -q
```

تغطي الاختبارات (`30 passed`) الصحة، الحماية الداخلية، البيانات غير الصالحة والمتعارضة، قواعد التوصيات ونسبة الرفض، صفر الطلبات، فصل قيم العملات السعودية واليمنية، التشخيص المتقدم (`top_liked_products`, `products_by_category`, `followers_count`, متوسط أسعار التصنيف)، مسار الإدارة الشاملة `platform-insights`، والتحقق من الصياغة عبر Gemini دون اختلاق الأرقام.

## الإعدادات والأمان

تستخدم الخدمة ملف `.env.example` مرجعًا لإعدادات التشغيل، بما في ذلك `AI_INTERNAL_TOKEN` الاختياري (فارغ محليًا)، ولا يجب إضافة أي مفتاح أو ملف `.env` إلى Git.
