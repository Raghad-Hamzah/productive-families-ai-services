# Image Search Service

خدمة البحث عن صور المنتجات باستخدام النموذج الهجين `CLIP-ViT-B-16+ConvNeXt-Tiny` (ببعد `1280` مع معالجة محايدة للألوان) وQdrant.

## التشغيل

تعمل الخدمة ضمن Docker Compose على المنفذ `5000`.

### منافذ Qdrant

- واجهة HTTP: `6333` — من الجهاز المضيف: `http://localhost:6333`، ومن حاويات Docker Compose: `http://qdrant:6333`.
- واجهة gRPC: `6334`.

تتصل خدمة البحث بـQdrant داخليًا عبر:

```text
http://qdrant:6333
```

من مجلد المشروع شغّلي:

```powershell
docker compose -f docker-compose.dev.yml up -d --build image-search
```

## المسارات

```text
GET    /api/v1/image-search/health
POST   /api/v1/image-search/upload
POST   /api/v1/image-search/search
DELETE /api/v1/image-search/images/{product_image_id}
```

## فحص الصحة

يعيد مسار الصحة حالة الخدمة، وحالة الاتصال بـQdrant، واسم نموذج استخراج المتجهات وبعده. يعيد `200` عند الجاهزية و`503` عند عدم الجاهزية.

```text
GET /api/v1/image-search/health
```

## رفع الصور

يستقبل المسار `POST /api/v1/image-search/upload` طلب `multipart/form-data` بالحقول التالية:

| الحقل | المطلوب | الوصف |
|---|---|---|
| `image` | نعم | ملف صورة صالح. |
| `product_image_id` | نعم | معرّف موجب لصورة المنتج. |
| `product_id` | نعم | معرّف موجب للمنتج. |

يستخرج المسار متجه الصورة ويخزنه في مجموعة `product_images` داخل Qdrant. إعادة الرفع بالمعرّف نفسه تستبدل المتجه السابق.

## البحث بالصور

يستقبل المسار `POST /api/v1/image-search/search` صورة وحقول `multipart/form-data` الاختيارية التالية:

| الحقل | المجال | الافتراضي |
|---|---:|---:|
| `top_k` | عدد صحيح من `1` إلى `20` | `5` |
| `score_threshold` | عدد من `0.0` إلى `1.0` | `0.52` (عبر `DEFAULT_SCORE_THRESHOLD`) |
| `deduplicate_products` | قيمة منطقية (`true`/`false` أو `unique_products`) | `false` |

`score_threshold` اختياري. عند غيابه تُستخدم العتبة الافتراضية `DEFAULT_SCORE_THRESHOLD` (`0.52`) لتصفية النتائج الضعيفة، ويمكن لأي طلب تمرير قيمة صريحة (بما فيها `0.0`) أو تعطيل الافتراضي بتفريغ `DEFAULT_SCORE_THRESHOLD`. وعند تفعيل `deduplicate_products=true` توسّع الخدمة الاستعلام في Qdrant وتجمع النتائج حسب `product_id` محتفظةً بأعلى درجة تشابه لكل منتج لدعم خريطة المتاجر وصفحة البحث.

يعيد البحث نتيجة بالشكل التالي:

```json
{
  "results": [
    {
      "product_image_id": 1001,
      "product_id": 2001,
      "score": 0.92
    }
  ]
}
```

يعيد المسار `400` عند صورة أو خيارات بحث غير صالحة، و`503` عند تعذر إتمام البحث بسبب خدمة AI أو Qdrant.

## حذف متجه صورة

```text
DELETE /api/v1/image-search/images/{product_image_id}
```

يعيد المسار `deleted: true` عند حذف المتجه، و`deleted: false` إذا لم يكن موجودًا. هذا السلوك يسمح بتكرار الحذف دون إرجاع `404`.

يعيد `400` عند استخدام معرّف غير صالح، و`503` عند تعذر الحذف من Qdrant.

## الاختبارات

اختبارات الوحدة:

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps --entrypoint python image-search -m pytest tests -q
```

النتيجة الحالية:

```text
38 passed, 1 skipped
```

يُتخطى ملف اختبار التكامل عند عدم تفعيل `RUN_INTEGRATION_TESTS=1`.

لتشغيل اختبارات التكامل مع Qdrant الحقيقي:

```powershell
docker compose -f docker-compose.dev.yml run --rm --no-deps -e RUN_INTEGRATION_TESTS=1 --entrypoint python image-search -m pytest tests/test_image_search_integration.py -q
```

نتيجة اختبار التكامل:

```text
6 passed
```

## الإعدادات

تستخدم الخدمة المتغيرات التالية:

```text
QDRANT_URL
QDRANT_COLLECTION
EMBEDDING_MODEL_NAME
DEFAULT_SCORE_THRESHOLD
IMAGE_SEARCH_TIMEOUT
AI_INTERNAL_TOKEN
```

تستخدم الخدمة حاليًا مهلة Qdrant مقدارها `30` ثانية. لا تضعي ملفات `.env` أو أسرارًا فعلية ضمن Git.

## حدود الصور والمتجهات

الحد الأقصى لحجم الصورة داخل الخدمة `10MB`. يفرض Django Backend حد المشروع `5MB` قبل إرسال الصورة إلى خدمة البحث.

تعتمد الخدمة على متجهات موحدة الطول بحجم `1280` ناتجة من دمج `CLIP ViT-B-16` (`512`) و`ConvNeXt-Tiny` (`768`) مع تمثيلات متعددة الزوايا ومحايدة للألوان، وتخزنها في مجموعة `product_images`.
