# Image Search Service

خدمة البحث عن صور المنتجات باستخدام EfficientNet-B0 وQdrant.

## التشغيل

تعمل الخدمة ضمن Docker Compose على المنفذ:

```text
5000
```

### منافذ Qdrant

- واجهة HTTP: `6333` — من الجهاز المضيف: `http://localhost:6333`، ومن حاويات Docker Compose: `http://qdrant:6333`.
- واجهة gRPC: `6334`.

تتصل خدمة البحث بـQdrant داخليًا عبر `http://qdrant:6333`.


من مجلد المشروع:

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

## الحذف

```text
DELETE /api/v1/image-search/images/{product_image_id}
```

يعيد المسار `deleted: true` عند حذف المتجه، و`deleted: false` إذا لم يكن موجودًا. لا يعيد `404` عند تكرار الحذف.

يعيد `400` عند استخدام معرف غير صالح، و`503` عند فشل Qdrant.

## الاختبارات

```powershell
docker compose -f docker-compose.dev.yml run --rm image-search pytest -q
```

لاختبارات التكامل مع Qdrant الحقيقي:

```powershell
docker compose -f docker-compose.dev.yml run --rm -e RUN_INTEGRATION_TESTS=1 image-search pytest -q tests/test_image_search_integration.py
```

## الإعدادات

تستخدم الخدمة:

```text
QDRANT_URL
QDRANT_COLLECTION
IMAGE_SEARCH_TIMEOUT
```

لا تضعي أي ملف `.env` أو مفتاح API داخل Git.

## ملاحظات

يبلغ الحد الأقصى الحالي للصورة داخل الخدمة 10MB. يجب أن يتحقق Django Backend وFrontend من الحد المعتمد للمشروع، وهو 5MB، قبل إرسال الصورة.

تعتمد الخدمة على متجهات بحجم 1280 ناتجة من EfficientNet-B0، وتخزنها في Collection باسم `product_images`.
