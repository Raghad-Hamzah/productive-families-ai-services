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
```

عند ضبط `AI_INTERNAL_TOKEN`، يتطلب مسار `merchant-insights` تمرير الترويسة `X-Internal-Service-Key` وإلا يعيد `401 unauthorized`، بينما يبقى مسار `/health` متاحًا لفحوص الجاهزية.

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
  "llm_model": null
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
- توصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

تفصل الخدمة قيم `total_order_value_sar` و`total_order_value_yer` تمامًا في الملخص والاستجابة دون جمعهما أو تحويلهما، ولا تنشئ أرقامًا أو منتجات أو مبيعات غير موجودة في الطلب.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python analytics -m pytest -q
```

تغطي الاختبارات (`25 passed`) الصحة، الحماية الداخلية، البيانات غير الصالحة والمتعارضة، قواعد التوصيات ونسبة الرفض، صفر الطلبات، وفصل قيم العملات السعودية واليمنية.

## الإعدادات والأمان

تستخدم الخدمة ملف `.env.example` مرجعًا لإعدادات التشغيل، بما في ذلك `AI_INTERNAL_TOKEN` الاختياري (فارغ محليًا)، ولا يجب إضافة أي مفتاح أو ملف `.env` إلى Git.
