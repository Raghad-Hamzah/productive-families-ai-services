# Coordinator Service

خدمة المنسق الذكي للمناسبات لمنصة سوق الأسر المنتجة. تستخرج احتياجات المستخدم عبر Gemini مع حماية من حقن الأوامر وهلوسة المنتجات، وتعود إلى وضع احتياطي آمن عند تعذر استدعاء النموذج.

## التشغيل

تعمل الخدمة ضمن Docker Compose على المنفذ:

```text
5002
```

من مجلد المشروع:

```powershell
docker compose -f docker-compose.dev.yml up -d --build coordinator
```

## المسارات

```text
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/respond
```

عند ضبط `AI_INTERNAL_TOKEN`، يتطلب مسار `respond` تمرير الترويسة `X-Internal-Service-Key` وإلا يعيد `401 unauthorized`، بينما يبقى مسار `/health` متاحًا لفحوص الجاهزية.

## فحص الصحة

يعيد المسار:

```text
GET /api/v1/coordinator/health
```

حالة Gemini والمنسق. مثال:

```json
{
  "healthy": true,
  "llm_ready": true,
  "agent_ready": true,
  "provider": "gemini",
  "model": "models/gemini-2.5-flash"
}
```

يعيد المسار `503` برسالة عامة آمنة (`reason: "service_unavailable"`) عند تعذر إنشاء عميل Gemini أو فشل فحصه، دون كشف تفاصيل الاستثناء في الاستجابة.

## طلب Respond

يستقبل المسار رسالة المستخدم وسجل المحادثة والمرشحات الحقيقية من Backend وحالة الاشتراك:

```text
POST /api/v1/coordinator/respond
```

مثال:

```json
{
  "message": "أريد عطرًا لزواج بميزانية 5000 ريال يمني في صنعاء مديرية السبعين",
  "session_id": 1002,
  "history": [
    { "role": "user", "content": "أبحث عن هدية" },
    { "role": "assistant", "content": "ما المناسبة التي تبحثين عن هدية لها؟" }
  ],
  "candidate_products": [
    {
      "product_id": 10,
      "name": "عطر ورد صنعاني",
      "price": "4500.00",
      "currency": "YER",
      "category_name": "عطور",
      "store_name": "متجر الياسمين",
      "governorate_name": "صنعاء",
      "district_name": "السبعين",
      "has_active_offer": false,
      "offer_price": null,
      "url": "/products/10"
    }
  ],
  "subscription_active": true,
  "subscription_status": "active"
}
```

### الحماية ومنع الهلوسة
- تفصل `GeminiService` الرسائل إلى `SystemMessage` و`history` (`HumanMessage`/`AIMessage` فقط) و`HumanMessage` نهائية تعزل `<candidate_products_json>` و`<user_message>` كبيانات غير موثوقة.
- تُحذف تلقائيًا أي معرفات منتجات لا تطابق حرفيًا `candidate_products` القادمة من Backend، وتُنسخ الأسعار والعملات والروابط من `candidate_products` فقط.
- إذا ذُكرت ميزانية بدون عملة صريحة (`SAR` أو `YER`)، يضبط المنسق `needs_clarification=true` و`ready_for_search=false` ويسأل عن العملة.
- إذا كان الاشتراك غير فعال (`subscription_active=false`)، يعيد `subscription_required=true` دون استدعاء Gemini.

## متغيرات البيئة

يستخدم Coordinator ملفًا محليًا اختياريًا غير متتبع:

```text
coordinator-service/.env
```

الملف المرجعي الآمن هو `coordinator-service/.env.example` ويتضمن:

```text
LLM_PROVIDER
LLM_MODEL_NAME
GOOGLE_API_KEY
COORDINATOR_TIMEOUT
FLASK_HOST
FLASK_PORT
AI_INTERNAL_TOKEN
```

لا تضعي `GOOGLE_API_KEY` أو `AI_INTERNAL_TOKEN` أو أي سر داخل Git أو التوثيق.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python coordinator -m pytest -q
```

تغطي الاختبارات (`43 passed`) عقود `v0.4`، جاهزية البحث والعملة، صد حقن الأوامر ومنع تسريب الأسرار وتثبيت رسائل الرفض الأمني، تصفية `candidate_products` ومنع الهلوسة، تعدد الأدوار، الاشتراك غير الفعال، التزامن، والحماية الداخلية.

## الأعمال المؤجلة (`v0.5`)

- الربط الحي مع Django Backend لتمرير `candidate_products` وحفظ الجلسات الدائمة.
- تحديث حزمة Gemini لاحقًا لإزالة تحذير تقادم `google.generativeai`.
