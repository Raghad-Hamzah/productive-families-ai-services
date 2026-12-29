# productive-families-ai-services

خدمات البحث بالصور والتحليلات وتنسيق الاستجابات لمنصة سوق الأسر المنتجة. يعمل المستودع كطبقة مستقلة تتكامل مع Django Backend.

## الخدمات

- **Image Search Service:** استخراج متجهات الصور باستخدام النموذج الهجين `CLIP-ViT-B-16+ConvNeXt-Tiny` (ببعد `1280` ومعالجة محايدة للألوان) والبحث عن الصور المتشابهة عبر Qdrant.
- **Analytics Service:** تحليل مؤشرات المتجر وإرجاع توصيات حتمية مبنية على بيانات Backend مع فصل `SAR` و`YER`.
- **Coordinator Service:** استخراج متطلبات المستخدم وترشيح المنتجات من `candidate_products` عبر Gemini مع حماية ضد حقن الأوامر ومنع الهلوسة ووضع احتياطي آمن.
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

تعمل الخدمة على المنفذ `5000`. وتستخدم دمج `CLIP ViT-B-16` (`512`) و`ConvNeXt-Tiny` (`768`) لإنتاج متجهات موحدة الطول ببعد `1280` وتخزينها في مجموعة `product_images` داخل Qdrant.

المسارات الرئيسية:

```text
GET    /api/v1/image-search/health
POST   /api/v1/image-search/upload
POST   /api/v1/image-search/search
DELETE /api/v1/image-search/images/{product_image_id}
```

يستقبل مسار البحث صورة وحقول البحث الاختيارية التالية:

| الحقل | الوصف |
|---|---|
| `top_k` | عدد النتائج من `1` إلى `20`، والافتراضي `5`. |
| `score_threshold` | حد اختياري للدرجة من `0.0` إلى `1.0`. عند غيابه تُطبَّق العتبة الافتراضية `DEFAULT_SCORE_THRESHOLD` (`0.52`). |
| `deduplicate_products` | خيار منطقي (`true`/`false` أو `unique_products`) لإزالة تكرار صور المنتج نفسه والاحتفاظ بأعلى درجة تشابه في البحث والخريطة. |

تتصل الخدمة بـQdrant داخليًا عبر `http://qdrant:6333` بمهلة `IMAGE_SEARCH_TIMEOUT` (`30` ثانية).

## Analytics Service

تعمل الخدمة على المنفذ `5001`، وتستقبل مؤشرات حقيقية محسوبة من Django Backend ثم تنشئ ملخصًا موجزًا وتوصيات إشعارية قصيرة ومنظمة (`icon_key` و`action_label`) للتاجر والإدارة عبر قواعد حتمية وصياغة اختيارية بـ Gemini (مع تحقق صارم يمنع اختلاق أي أرقام).

المسارات الرئيسية:

```text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
POST /api/v1/analytics/platform-insights
```

تركّز التحليلات على عدد الطلبات، الإكمال، الإعجابات، المتابعات، العروض، وحالات المنتجات والمتاجر، و«حملات المناسبات الخاصة والمواسم»، وتعتبر حقلي المبيعات (`total_order_value_sar` و`total_order_value_yer`) اختياريين دون الاعتماد عليهما في التوصيات، مع رفض القيم السالبة أو المتعارضة (`400 invalid_metrics`).

## Coordinator Service

تعمل الخدمة على المنفذ `5002`.

المسارات الرئيسية:

```text
GET  /health
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/transcribe
POST /api/v1/coordinator/speak
POST /api/v1/coordinator/chat
POST /api/v1/coordinator/plan
POST /api/v1/coordinator/swap
POST /api/v1/coordinator/respond
```

تشغّل الخدمة محرك التنسيق الهجين (`hybrid-constraint-orchestrator-v1`) مع تفريغ الصوت باللهجة العربية (`POST /api/v1/coordinator/transcribe`) عبر Gemini Multimodal بحد أقصى `10 MB`، والنطق العربي العصبي (`POST /api/v1/coordinator/speak`) عبر `edge-tts`، ونقطة الحوار الطبيعي التفاعلي (`POST /api/v1/coordinator/chat`) التي تجيب عن استفسارات منصة «نتاج» وتدعم صورة الإلهام ومطابقتها مباشرة مع ملخص الكتالوج (`matched_product_ids`)، وتعزيز النتائج المتشابهة بصريًا (`visually_matched_product_ids`)، ومراعاة عدد الضيوف (`guest_count`)، وتقدير خيارات ميزانية حقيقية (`budget_options`) عند غياب الميزانية، وإرجاع أقرب البدائل برسالة واضحة عند عدم توفر تطابق تام.

## الأسرار ومتغيرات البيئة

- لا تضعي أي ملف `.env` أو سر داخل Git. استخدمي ملفات `.env.example` في الجذر وداخل الخدمات لمعرفة أسماء المتغيرات المطلوبة.
- عند ضبط `AI_INTERNAL_TOKEN`، تتحقق الخدمات من الترويسة `X-Internal-Service-Key` وترفض الطلبات غير المطابقة بـ `401 unauthorized` (مع استثناء `/health`).
- يستخدم Coordinator ملفًا محليًا اختياريًا: `coordinator-service/.env`.

## الحالة الحالية

تم اعتماد وتثبيت **الإصدار الخامس (`v0.5`)** ودمج جميع التحديثات العاجلة التي نُفّذت بعد `v0.4` على فرع `feat/v07-vision-snapshot-tts` (انظري [توثيق v0.5](docs/releases/ai-services/v0.5.md)).

اجتازت الاختبارات التالية داخل Docker:

```text
Image Search: 38 passed, 1 skipped
Image Search Integration: 6 passed
Analytics: 33 passed
Coordinator: 94 passed, 1 warning
```

تحذير Coordinator متعلق بتبعية `google.generativeai` القديمة ولا يمنع نجاح الاختبارات.

حاويات Qdrant وImage Search وAnalytics وCoordinator بحالة `healthy` وتعيد `200` على مسارات `/health`.

## الخطوة القادمة بعد `v0.5`

- المراجعة والتطوير والتثبيت الشامل والمستقل لخدمة `coordinator-service` بعد استقرار أساس المنصة.
- دمج فرع العمل الحالي عبر Pull Request إلى `main`.
- ترحيل تبعية `langchain-google-genai` مستقبلًا لإزالة تحذير تقادم `google.generativeai`.

## توثيق الإصدارات

يُوثَّق كل إصدار بشكل مستقل داخل مجلد `docs/`:

- [الفهرس العام للتوثيق](docs/README.md)
- [فهرس إصدارات خدمات الذكاء الاصطناعي](docs/releases/ai-services/README.md)
