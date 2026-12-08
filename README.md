# productive-families-ai-services

خدمات الذكاء الاصطناعي لمنصة سوق الأسر المنتجة. يعمل المستودع كطبقة مستقلة تتكامل مع Django Backend، ويحتوي على خدمات البحث بالصور والتحليلات والمنسق الذكي.

## الخدمات

- **Image Search Service:** استخراج Embeddings باستخدام EfficientNet-B0 والبحث عن الصور المتشابهة عبر Qdrant.
- **Analytics Service:** تحليل مؤشرات المتجر وإرجاع توصيات مبنية على بيانات يرسلها Backend دون اختراع أرقام.
- **Coordinator Service:** استخراج متطلبات المستخدم للمناسبات باستخدام Gemini مع وضع احتياطي آمن عند تعذر استخدام النموذج.
- **Qdrant:** تخزين متجهات صور المنتجات والبحث فيها.

## المنافذ

| الخدمة | المنفذ |
|---|---:|
| Image Search | 5000 |
| Analytics | 5001 |
| Coordinator | 5002 |
| Qdrant HTTP | 6333 |
| Qdrant gRPC | 6334 |

## التشغيل باستخدام Docker Compose

شغّلي Docker Desktop، ثم نفذي الأمر من مجلد المشروع:

```powershell
docker compose -f docker-compose.dev.yml up -d --build
```

تحققي من حالة الحاويات:

```powershell
docker compose -f docker-compose.dev.yml ps
```

يجب أن تظهر خدمات Qdrant وImage Search وAnalytics وCoordinator بحالة `healthy`.

لإيقاف البيئة:

```powershell
docker compose -f docker-compose.dev.yml down
```

## فحص الصحة

مسارات فحص الصحة:

```text
GET http://localhost:5000/api/v1/image-search/health
GET http://localhost:5001/api/v1/analytics/health
GET http://localhost:5002/api/v1/coordinator/health
```

في PowerShell يمكن تنفيذ الفحوص بهذه الأوامر:

```powershell
Invoke-RestMethod "http://localhost:5000/api/v1/image-search/health" |
    ConvertTo-Json -Depth 10

Invoke-RestMethod "http://localhost:5001/api/v1/analytics/health" |
    ConvertTo-Json -Depth 10

Invoke-RestMethod "http://localhost:5002/api/v1/coordinator/health" |
    ConvertTo-Json -Depth 10
```

## اختبارات الخدمات

شغّلي اختبارات كل خدمة داخل Docker:

```powershell
docker compose -f docker-compose.dev.yml run --rm image-search pytest -q
docker compose -f docker-compose.dev.yml run --rm analytics pytest -q
docker compose -f docker-compose.dev.yml run --rm coordinator pytest -q
```

لتشغيل اختبارات التكامل مع Qdrant الحقيقي:

```powershell
docker compose -f docker-compose.dev.yml run --rm -e RUN_INTEGRATION_TESTS=1 image-search pytest -q tests/test_image_search_integration.py
```

اختبارات التكامل لا تعمل افتراضيًا مع اختبارات Unit، ولا تعمل إلا عند تمرير:

```text
RUN_INTEGRATION_TESTS=1
```

## Image Search Service

المنفذ:

```text
5000
```

المسارات الرئيسية:

```text
GET    /api/v1/image-search/health
POST   /api/v1/image-search/upload
POST   /api/v1/image-search/search
DELETE /api/v1/image-search/images/{product_image_id}
```

يستخدم المسار `upload` نموذج EfficientNet-B0 لاستخراج المتجه، ثم يخزنه في Collection باسم `product_images` داخل Qdrant.

يستخدم المسار `search` صورة الاستعلام للبحث عن الصور الأقرب وإرجاع المنتجات المرتبطة بالمتجهات.

يستخدم مسار الحذف:

```text
DELETE /api/v1/image-search/images/{product_image_id}
```

ويعيد:

```json
{
  "product_image_id": 1001,
  "deleted": true
}
```

عند حذف المتجه بنجاح، ويعيد:

```json
{
  "product_image_id": 1001,
  "deleted": false
}
```

إذا لم يكن المتجه موجودًا مسبقًا. هذا السلوك idempotent ولا يعيد `404` عند تكرار الحذف.

## Analytics Service

المنفذ:

```text
5001
```

المسارات الرئيسية:

```text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
```

تستقبل الخدمة مؤشرات حقيقية محسوبة من Django Backend، ثم تنشئ توصيات منظمة باستخدام قواعد ثابتة.

لا تضيف الخدمة أرقامًا أو منتجات أو بيانات غير موجودة في الطلب. وتشمل القواعد الحالية:

- المنتجات قليلة الطلب.
- الطلبات المرفوضة.
- عدم وجود منتجات نشطة.
- توصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

## Coordinator Service

المنفذ:

```text
5002
```

المسارات الرئيسية:

```text
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/respond
```

يستخدم Coordinator نموذج Gemini عند توفره، ويعيد:

```text
source = "llm"
```

عند نجاح استدعاء النموذج.

عند تعذر استدعاء Gemini، يستخدم وضعًا احتياطيًا آمنًا ويعيد:

```text
source = "fallback"
```

يحاول الوضع الاحتياطي استخراج البيانات المذكورة صراحة في رسالة المستخدم، مثل:

- المناسبة.
- نوع المنتج.
- الميزانية.
- المحافظة.
- المديرية.

لا يخترع الوضع الاحتياطي منتجات أو أسعارًا أو عروضًا غير موجودة في الرسالة.

## الأسرار ومتغيرات البيئة

لا تضعي أي مفتاح API أو ملف `.env` داخل Git.

يستخدم Coordinator ملفًا محليًا اختياريًا:

```text
coordinator-service/.env
```

الملف المرجعي الآمن الذي يمكن رفعه إلى Git هو:

```text
coordinator-service/.env.example
```

يجب وضع مفتاح Gemini في الملف المحلي فقط عند الحاجة إلى تشغيل Gemini فعليًا، مع عدم رفع الملف إلى GitHub.

## الحالة الحالية

تم تنفيذ ما يلي:

- تشغيل الخدمات الأربع باستخدام Docker Compose.
- إضافة Healthchecks إلى Qdrant والخدمات الثلاث.
- ربط الخدمات باستخدام `depends_on` مع شرط `service_healthy`.
- تحميل أوزان EfficientNet-B0 أثناء بناء صورة Image Search.
- إضافة مسار حذف متجه صورة المنتج.
- إضافة اختبارات Unit لخدمات Image Search وAnalytics وCoordinator.
- إضافة اختبارات Integration مع Qdrant الحقيقي.
- اختبار حالات فشل Qdrant وFallback وHealth.
- التأكد من عدم وجود مفاتيح API أو ملفات `.env` ضمن الملفات المتتبعة.

نتائج الاختبارات الحالية:

```text
Image Search: 20 passed, 1 skipped
Analytics: 9 passed
Coordinator: 9 passed, 1 warning
Integration: 5 passed
```

تحذير Coordinator متعلق بتبعية Gemini القديمة، ولا يمنع نجاح الاختبارات.

## الأعمال المتبقية للإصدار v0.3

- تكامل Django Backend مع رفع الصور وحذف أو استبدال `ProductImage`.
- اعتماد عقد التكامل النهائي في المستودع الرئيسي للفريق.
- تطبيق حد الحجم والصيغ المعتمد من Backend وFrontend قبل إرسال الصور.
- تمرير نتائج المنتجات الحقيقية إلى Coordinator.
- تطوير سجل المحادثة والحوار متعدد الخطوات.
- إضافة تكامل كامل بين Backend وخدمات الذكاء الاصطناعي.

## توثيق الإصدارات

يُوثَّق كل إصدار بشكل مستقل ومنظم داخل مجلد `docs/`:

- [الفهرس العام للتوثيق](docs/README.md)
- [فهرس إصدارات خدمات الذكاء الاصطناعي](docs/releases/ai-services/README.md)
