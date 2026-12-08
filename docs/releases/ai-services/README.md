# فهرس إصدارات خدمات الذكاء الاصطناعي (`ai-services`)

يوثّق هذا المجلد التطور الفعلي لخدمات الذكاء الاصطناعي الثلاث (`image-search-service`, `analytics-service`, `coordinator-service`) في كل إصدار.

## جدول الإصدارات

| الإصدار | الفترة | الحالة | أبرز ما نُفذ | ملف التوثيق |
|---|---|---|---|---|
| `v0.1` | 30 نوفمبر – 3 ديسمبر 2026 | مكتمل ومُدمج في `main` | تأسيس الخدمات الثلاث في Docker، تشغيل Qdrant `v1.13.4`، تنفيذ `EfficientNet-B0` و`Qdrant` و`Analytics` الحتمي و`Coordinator` مع `Gemini` و`Fallback`، و17 اختبار وحدة | [v0.1.md](v0.1.md) |
| `v0.2` | 4 – 9 ديسمبر 2026 | مكتمل ومُدمج (جاهز للتكامل في `v0.3`) | إضافة `Healthchecks` و`service_healthy`، تخزين أوزان `EfficientNet-B0` بالصورة، مسار الحذف Idempotent، `IMAGE_SEARCH_TIMEOUT`، توحيد أخطاء البحث بالصورة، اختبارات التكامل مع Qdrant، وتقوية `Analytics` و`Coordinator` | [v0.2.md](v0.2.md) |

## قاعدة الإضافة للإصدارات القادمة

عند إغلاق أي إصدار جديد (`v0.3`, `v0.4`, `v0.5`, `v1.0`) يُنشأ ملف `docs/releases/ai-services/vX.Y.md` وفق القالب الموحد، ويُضاف صف جديد في الجدول أعلاه وفي `docs/README.md`.