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

تتحقق الخدمة من أن `store_id` والمؤشرات صالحة، وتعيد `400` عند وجود بيانات غير صالحة.

## قواعد التوصيات الحالية

تستخدم الخدمة قواعد ثابتة للحالات التالية:

- وجود منتجات قليلة الطلب.
- وجود طلبات مرفوضة.
- عدم وجود منتجات نشطة.
- توصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

تعيد الخدمة القيم المستلمة من Backend، ولا تنشئ أرقامًا أو منتجات أو مبيعات غير موجودة في الطلب.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm analytics pytest -q
```

تغطي الاختبارات الصحة، البيانات غير الصالحة، قواعد التوصيات، صفر الطلبات، وقيم العملات السعودية واليمنية.

## الإعدادات والأمان

لا تستخدم الخدمة مفتاح API حاليًا، ولا يجب إضافة أي مفتاح أو ملف `.env` إلى Git.

تعتمد الخدمة على بيانات Backend المرسلة في الطلب، ولا تتصل مباشرة بقاعدة بيانات المتجر.
