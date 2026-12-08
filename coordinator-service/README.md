# Coordinator Service

خدمة المنسق الذكي للمناسبات لمنصة سوق الأسر المنتجة. تستخرج احتياجات المستخدم، وتستخدم Gemini عند توفره، ثم تعود إلى وضع احتياطي آمن عند تعذر استدعاء النموذج.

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

يعيد المسار `503` عند تعذر إنشاء عميل Gemini أو فشل فحصه.

## طلب Respond

يستقبل المسار رسالة المستخدم وحالة الاشتراك:

```text
POST /api/v1/coordinator/respond
```

مثال:

```json
{
  "message": "أريد عطرًا لزواج بميزانية 50000 في صنعاء",
  "session_id": 1002,
  "subscription_active": true
}
```

يستخرج Coordinator البيانات المذكورة في الرسالة، مثل:

- المناسبة.
- نوع المنتج.
- الميزانية.
- المحافظة.
- المديرية.

لا ينشئ Coordinator منتجات أو أسعارًا أو عروضًا غير موجودة. تعاد قائمة `products` فارغة حتى يرسل Backend المنتجات الحقيقية في التكامل القادم.

## مصدر الاستجابة

عند نجاح Gemini:

```text
source = "llm"
```

عند تعذر Gemini أو انتهاء المهلة:

```text
source = "fallback"
```

يستخدم fallback البيانات المذكورة نصيًا فقط، ويترك الحقول غير المذكورة فارغة.

## متغيرات البيئة

يستخدم Coordinator ملفًا محليًا اختياريًا:

```text
coordinator-service/.env
```

الملف المرجعي الآمن هو:

```text
coordinator-service/.env.example
```

يتضمن الإعدادات العامة:

```text
LLM_PROVIDER
LLM_MODEL_NAME
GOOGLE_API_KEY
COORDINATOR_TIMEOUT
```

لا تضعي `GOOGLE_API_KEY` أو أي سر داخل Git أو داخل التوثيق. ضعيه في ملف `.env` المحلي فقط، والملف مستبعد من Git بواسطة `.gitignore` و`.dockerignore`.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm coordinator pytest -q
```

تغطي الاختبارات الاشتراك غير الفعال، fallback، نجاح Gemini، استخراج البيانات، والتحقق من Health.

## الأعمال المؤجلة

- تمرير منتجات حقيقية من Django Backend.
- ربط نتائج البحث والتحليلات بالمنسق.
- دعم سجل المحادثة متعدد الخطوات.
- تفعيل إدارة الحالة الدائمة عند جاهزية تكامل Backend.
