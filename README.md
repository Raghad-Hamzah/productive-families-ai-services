# productive-families-ai-services

خدمات البحث بالصور والتحليلات وتنسيق الاستجابات لمنصة سوق الأسر المنتجة. يعمل المستودع كطبقة مستقلة تتكامل مع Django Backend.

## الخدمات

- **Image Search Service:** استخراج متجهات الصور باستخدام EfficientNet-B0 والبحث عن الصور المتشابهة عبر Qdrant.
- **Analytics Service:** تحليل مؤشرات المتجر وإرجاع توصيات مبنية على بيانات يرسلها Backend دون اختراع أرقام.
- **Coordinator Service:** تنظيم استجابة المساعد بناءً على إعدادات البيئة، مع وضع احتياطي عند تعذر استخدام النموذج الخارجي.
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

شغّلي Docker Desktop، ثم نفّذي الأمر من مجلد المشروع:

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

```text
GET http://localhost:5000/api/v1/image-search/health
GET http://localhost:5001/api/v1/analytics/health
GET http://localhost:5002/api/v1/coordinator/health
```

يمكن تنفيذ الفحوص من PowerShell:

```powershell
Invoke-RestMethod "http://localhost:5000/api/v1/image-search/health" |
    ConvertTo-Json -Depth 10

Invoke-RestMethod "http://localhost:5001/api/v1/analytics/health" |
    ConvertTo-Json -Depth 10

Invoke-RestMethod "http://localhost:5002/api/v1/coordinator/health" |
    ConvertTo-Json -Depth 10
```

## اختبارات الخدمات

نفّذي اختبارات الخدمات داخل Docker:

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python image-search -m pytest tests -q
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python analytics -m pytest -q
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python coordinator -m pytest -q
```

لتشغيل اختبارات التكامل مع Qdrant الحقيقي:

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps -e RUN_INTEGRATION_TESTS=1 --entrypoint python image-search -m pytest tests/test_image_search_integration.py -q
```

تُتخطى اختبارات التكامل عند عدم ضبط `RUN_INTEGRATION_TESTS=1`.

## Image Search Service

تعمل الخدمة على المنفذ `5000`. وتستخدم EfficientNet-B0 لاستخراج المتجهات، ثم تخزنها في مجموعة `product_images` داخل Qdrant.

المسارات الرئيسية:

```text
GET    /api/v1/image-search/health
POST   /api/v1/image-search/upload
POST   /api/v1/image-search/search
DELETE /api/v1/image-search/images/{product_image_id}
```

يستقبل مسار البحث صورة وحقلي البحث الاختياريين التاليين:

| الحقل | الوصف |
|---|---|
| `top_k` | عدد النتائج من `1` إلى `20`، والافتراضي `5`. |
| `score_threshold` | حد اختياري للدرجة من `0.0` إلى `1.0`. إذا لم يُرسل، لا يُمرّر حد درجة إلى Qdrant. |

يرجع البحث قائمة نتائج تحتوي على `product_image_id` و`product_id` و`score`. ويعيد `400` عند الصورة أو خيارات البحث غير الصالحة، و`503` عند تعذر إتمام البحث.

يستقبل مسار الرفع `image` و`product_image_id` و`product_id`. بعد إنشاء المتجه أو استبداله يعيد نتيجة فهرسة الصورة.

يحذف المسار `DELETE /api/v1/image-search/images/{product_image_id}` متجه الصورة المحددة. يعيد `deleted: true` عند حذف المتجه، و`deleted: false` إذا لم يكن موجودًا. تكرار الحذف لا يعيد `404`.

تتصل الخدمة بـQdrant داخليًا عبر `http://qdrant:6333`. يستخدم عميل Qdrant مهلة `IMAGE_SEARCH_TIMEOUT`، وقيمتها الحالية `30` ثانية.

## Analytics Service

تعمل الخدمة على المنفذ `5001`، وتستقبل مؤشرات حقيقية محسوبة من Django Backend ثم تنشئ توصيات منظمة باستخدام قواعد ثابتة.

المسارات الرئيسية:

```text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
```

لا تضيف الخدمة أرقامًا أو منتجات أو بيانات غير موجودة في الطلب. وتشمل القواعد الحالية المنتجات قليلة الطلب، والطلبات المرفوضة، وعدم وجود منتجات نشطة، وتوصية افتراضية عند عدم وجود حالة تستدعي تنبيهًا.

## Coordinator Service

تعمل الخدمة على المنفذ `5002`.

المسارات الرئيسية:

```text
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/respond
```

تستخدم الخدمة إعدادات البيئة لتحديد مسار إنشاء الاستجابة. عند تعذر النموذج الخارجي تستخدم وضعًا احتياطيًا لاستخراج البيانات المذكورة صراحة في الرسالة، مثل المناسبة ونوع المنتج والميزانية والمحافظة والمديرية.

لا يخترع الوضع الاحتياطي منتجات أو أسعارًا أو عروضًا غير موجودة في الرسالة.

## الأسرار ومتغيرات البيئة

لا تضعي أي ملف `.env` أو سر داخل Git. استخدمي ملفات `.env.example` لمعرفة أسماء المتغيرات المطلوبة، واحتفظي بالقيم الفعلية في ملفات البيئة المحلية غير المتتبعة.

يستخدم Coordinator ملفًا محليًا اختياريًا:

```text
coordinator-service/.env
```

## الحالة الحالية

اكتملت التغييرات الفنية لإصدار `v0.3` على الفرع:

```text
feat/v03-image-search-integration
```

تشمل التغييرات إضافة `score_threshold` الاختياري، وتأمين تهيئة خدمات Embedding وQdrant عند الطلبات المتزامنة، والتحقق من تكامل البحث بالصورة مع Django.

اجتازت الاختبارات والسيناريوهات التالية:

```text
Image Search: 28 passed, 1 skipped
Image Search Integration: 6 passed
Analytics: 9 passed
Coordinator: 9 passed, 1 warning
Backend: 128 passed
```

تحذير Coordinator متعلق بتبعية قديمة ولا يمنع نجاح الاختبارات.

نجح الاختبار الحي لرفع الصورة وفهرستها والبحث عنها، وحذف المتجه عند الأرشفة، وإعادة فهرسته عند إعادة التنشيط، وحذفه عند حذف الصورة. كما أعاد البحث `503` عند توقف خدمة البحث أو Qdrant. وعند توقف خدمة البحث أثناء الرفع، أعاد Backend `201` مع `ai_indexed: false` مع حفظ الصورة ومصغرتها.

ظهرت المنتجات المتوقعة في المرتبة الأولى في `3/3` عمليات البحث ضمن فحص صور أولي صغير، وليس تقييمًا إحصائيًا رسميًا.

حاويات Qdrant وImage Search وAnalytics وCoordinator بحالة `healthy` بعد الفحوص. لم يُدمج إصدار `v0.3` في `main` بعد.

## الأعمال المتبقية للإصدار v0.3

- استكمال سجل الإصدار وتحديث فهارس التوثيق وملفات README.
- فتح PR بعد اكتمال التوثيق، ثم اجتياز فحوصه ومراجعته قبل الدمج.
- تحديث عقد التكامل في مستودع المنصة ليشمل حذف متجه الصورة وخيار `score_threshold`.

تطوير الحوار متعدد الخطوات وتمرير نتائج المنتجات الفعلية إلى Coordinator مؤجل إلى `v0.5`.

## توثيق الإصدارات

يُوثَّق كل إصدار بشكل مستقل داخل مجلد `docs/`:

- [الفهرس العام للتوثيق](docs/README.md )
- [فهرس إصدارات خدمات الذكاء الاصطناعي](docs/releases/ai-services/README.md)
