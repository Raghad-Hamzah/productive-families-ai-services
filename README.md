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

يستقبل مسار البحث صورة وحقلي البحث الاختياريين التاليين:

| الحقل | الوصف |
|---|---|
| `top_k` | عدد النتائج من `1` إلى `20`، والافتراضي `5`. |
| `score_threshold` | حد اختياري للدرجة من `0.0` إلى `1.0`. عند غيابه تُطبَّق العتبة الافتراضية `DEFAULT_SCORE_THRESHOLD` (`0.52`). |

تتصل الخدمة بـQdrant داخليًا عبر `http://qdrant:6333` بمهلة `IMAGE_SEARCH_TIMEOUT` (`30` ثانية).

## Analytics Service

تعمل الخدمة على المنفذ `5001`، وتستقبل مؤشرات حقيقية محسوبة من Django Backend ثم تنشئ ملخصًا تشخيصيًا وتوصيات منظمة للتاجر والإدارة عبر قواعد حتمية وصياغة اختيارية بـ Gemini (مع تحقق صارم يمنع اختلاق أي أرقام).

المسارات الرئيسية:

```text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
POST /api/v1/analytics/platform-insights
```

تشمل التحليلات: `top_products`، `low_demand_products`، ارتفاع نسبة الرفض (`rejected_orders / total_orders >= 20%`) ومراجعة الطلبات المرفوضة، `active_products == 0`، `active_offers == 0`، `participating_campaigns == 0`، تحويل الإعجابات إلى طلبات وعروض (`top_liked_products`, `total_likes`)، تنويع التصنيفات (`products_by_category`)، مقارنة التسعير بمتوسط التصنيف مع فصل `SAR` و`YER` تمامًا، استثمار المتابعين (`followers_count`)، وتوصيات الإدارة الشاملة (`/platform-insights`)، مع رفض القيم السالبة أو المتعارضة (`400 invalid_metrics`).

## Coordinator Service

تعمل الخدمة على المنفذ `5002`.

المسارات الرئيسية:

```text
GET  /health
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/transcribe
POST /api/v1/coordinator/chat
POST /api/v1/coordinator/plan
POST /api/v1/coordinator/swap
POST /api/v1/coordinator/respond
```

تشغّل الخدمة محرك التنسيق الهجين (`hybrid-constraint-orchestrator-v1`) مع تفريغ الصوت باللهجة العربية (`POST /api/v1/coordinator/transcribe`) عبر Gemini Multimodal بحد أقصى `10 MB`، ونقطة الحوار الطبيعي التفاعلي (`POST /api/v1/coordinator/chat`) التي تدعم أيضًا صورة الإلهام (`image_base64` و`image_mime_type`)، وتعزيز النتائج المتشابهة بصريًا (`visually_matched_product_ids`)، ومراعاة عدد الضيوف (`guest_count`)، وتقدير خيارات ميزانية حقيقية من أسعار الكتالوج (`budget_options`) عند غياب الميزانية، إلى جانب التخطيط المالي والجغرافي (`POST /api/v1/coordinator/plan`) والتكتل المكاني (`same_district` > `same_governorate` > `other` + `Haversine`) والاستبدال الذكي (`POST /api/v1/coordinator/swap`) حتميًا من `candidates` فقط دون اختراع منتجات أو أسعار، مع التراجع الآمن (`fallback`) عند تعذر النموذج والحفاظ على التوافق الخلفي لمسار `respond` في `v0.4`.

## الأسرار ومتغيرات البيئة

- لا تضعي أي ملف `.env` أو سر داخل Git. استخدمي ملفات `.env.example` في الجذر وداخل الخدمات لمعرفة أسماء المتغيرات المطلوبة.
- عند ضبط `AI_INTERNAL_TOKEN`، تتحقق الخدمات من الترويسة `X-Internal-Service-Key` وترفض الطلبات غير المطابقة بـ `401 unauthorized` (مع استثناء `/health`).
- يستخدم Coordinator ملفًا محليًا اختياريًا: `coordinator-service/.env`.

## الحالة الحالية

تم دمج `v0.4` في `main` (`PR #14`)، ونُفّذت ترقية دقة البحث بالصورة على فرع `feat/upgrade-image-search-model` (النموذج الهجين `CLIP-ViT-B-16+ConvNeXt-Tiny` + `DEFAULT_SCORE_THRESHOLD=0.52`).

اجتازت الاختبارات التالية داخل Docker:

```text
Image Search: 34 passed, 1 skipped
Image Search Integration: 6 passed
Analytics: 30 passed
Coordinator: 79 passed, 1 warning
```

تحذير Coordinator متعلق بتبعية `google.generativeai` القديمة ولا يمنع نجاح الاختبارات.

حاويات Qdrant وImage Search وAnalytics وCoordinator بحالة `healthy` وتعيد `200` على مسارات `/health`.

## الأعمال المتبقية للإصدار `v0.5`

- تكامل Django Backend الفعلي مع `analytics-service` و`coordinator-service` وتمرير `candidate_products`.
- اعتماد تحديثات عقود `v0.4` في `AI_CONTRACTS.md` داخل مستودع المنصة الرئيسي.
- حفظ سجل المحادثات الدائم في Backend عبر `CoordinatorSession` و`CoordinatorMessage`.

## توثيق الإصدارات

يُوثَّق كل إصدار بشكل مستقل داخل مجلد `docs/`:

- [الفهرس العام للتوثيق](docs/README.md)
- [فهرس إصدارات خدمات الذكاء الاصطناعي](docs/releases/ai-services/README.md)
