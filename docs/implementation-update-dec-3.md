# توثيق تنفيذ وتحديث خطة خدمات الذكاء الاصطناعي

## معلومات المشروع

-  `productive-families-ai-services`
- فترة التنفيذ: من 30 نوفمبر إلى 3 ديسمبر 2026
- مديرة التنفيذ: Raghad Hamzah
- فرع التكامل: `integration/dec-3`
- Pull Request: `integration/dec-3 → main`
- عنوان Pull Request: `feat: دمج تكامل خدمات الذكاء الاصطناعي`

تهدف هذه الوثيقة إلى توثيق ما تم تنفيذه فعليًا في مستودع خدمات الذكاء الاصطناعي، وتوضيح الاختيارات التقنية التي تغيرت عن الخطة الأصلية وأسباب تغييرها.

---

## 1. المعمارية العامة

يتكون النظام من المسار العام التالي:

~~~text
React
  ↓
Django Backend / Django REST Framework
  ↓
AI Gateway
  ↓
AI Services
~~~

خدمات الذكاء الاصطناعي المنفذة:

~~~text
Image Search Service  → EfficientNet-B0 + Qdrant
Analytics Service     → Deterministic Rule-Based Logic
Coordinator Service   → Gemini API + LangChain + Pydantic
~~~
> ملاحظة: تمت إضافة LangGraph كاعتمادية تمهيدًا لإدارة الحالة والجلسات متعددة الخطوات في الإصدار v0.5، لكنه غير مستخدم فعليًا في الإصدار الحالي.



قواعد التكامل الرئيسية:

- Backend هو مصدر الحقيقة للمنتجات والأسعار والتوفر والمواقع الجغرافية.
- لا تعتمد خدمات الذكاء الاصطناعي على اختراع بيانات تجارية.
- لا يتم تخزين Image Embeddings داخل PostgreSQL.
- يتم استخدام Qdrant لتخزين المتجهات والبحث عنها.
- لا يتم عرض أي منتج أو سعر إلا إذا وصلت بياناته من Backend.
- ملف `.env` لا يتم رفعه إلى GitHub.
- مفاتيح API لا يتم وضعها داخل الكود أو ملفات التوثيق.

---

## 2. خدمة البحث بالصورة Image Search Service

### 2.1 الهدف

تستقبل الخدمة صور المنتجات أو صور البحث، وتحولها إلى متجهات رقمية، ثم تستخدم Qdrant للبحث عن الصور المتشابهة.

### 2.2 التقنيات المستخدمة

- Flask
- Python
- Pydantic
- EfficientNet-B0
- PyTorch
- Torchvision
- Pillow
- Qdrant
- Docker
- Pytest

### 2.3 الإعدادات الرئيسية

~~~text
Embedding Model: EfficientNet-B0
Embedding Dimension: 1280
Vector Database: Qdrant
Qdrant Version: v1.13.4
Qdrant Collection: product_images
Service Port: 5000
~~~

تم تثبيت إصدار Qdrant على:

~~~text
qdrant/qdrant:v1.13.4
~~~

وذلك بعد ظهور مشكلات توافق وتشغيل مع الإصدارات الأحدث أثناء بيئة Windows وDocker Desktop.

### 2.4 المسارات المنفذة

~~~text
GET  /api/v1/image-search/health
POST /api/v1/image-search/upload
POST /api/v1/image-search/search
~~~

### 2.5 وظيفة فحص الصحة

يفحص المسار:

~~~text
GET /api/v1/image-search/health
~~~

العناصر التالية:

- إمكانية الوصول إلى Qdrant.
- جاهزية Collection الخاصة بالصور.
- تحميل خدمة استخراج المتجهات.
- توافق حجم المتجه مع القيمة المتوقعة `1280`.

عند الجاهزية يعيد المسار نتيجة مثل:

~~~json
{
  "healthy": true,
  "qdrant": true,
  "embedding_model": "EfficientNet-B0",
  "embedding_dimension": 1280
}
~~~

وعند توقف Qdrant يعيد HTTP 503 وحالة غير صحية.

### 2.6 رفع صورة إلى Qdrant

يستقبل المسار:

~~~text
POST /api/v1/image-search/upload
~~~

البيانات التالية:

- الصورة.
- `product_image_id`
- `product_id`

ثم ينفذ الخطوات التالية:

1. التحقق من وجود الصورة.
2. التحقق من أن المعرّفات أعداد موجبة.
3. استخراج المتجه من الصورة باستخدام EfficientNet-B0.
4. التأكد من وجود Collection في Qdrant.
5. تخزين المتجه مع بيانات المنتج.
6. إعادة نتيجة الفهرسة.

مثال على نتيجة ناجحة:

~~~json
{
  "indexed": true,
  "product_id": 2001,
  "product_image_id": 1001
}
~~~

### 2.7 البحث عن الصور المتشابهة

يستقبل المسار:

~~~text
POST /api/v1/image-search/search
~~~

صورة البحث وقيمة اختيارية:

~~~text
top_k
~~~

ثم:

1. يحول صورة البحث إلى متجه.
2. يرسل المتجه إلى Qdrant.
3. يستقبل أقرب النتائج.
4. يعيد المعرّفات ودرجة التشابه.

مثال:

~~~json
{
  "results": [
    {
      "product_id": 2001,
      "product_image_id": 1001,
      "score": 0.99999994
    }
  ]
}
~~~

### 2.8 التحقق الفعلي

تم التحقق من:

- تحميل EfficientNet-B0 بنجاح.
- أن حجم المتجه الناتج هو `1280`.
- إنشاء Collection باسم `product_images`.
- فهرسة صورة اختبار.
- تنفيذ بحث بصورة مشابهة.
- إرجاع `product_image_id`.
- إرجاع `product_id`.
- إرجاع درجة التشابه.
- ظهور HTTP 503 عند توقف Qdrant.
- عودة الحالة إلى `healthy: true` بعد إعادة تشغيل Qdrant.

> ملاحظة: تفرض الخدمة حاليًا حدًا أقصى قدره 10 MB لملف الصورة كإجراء حماية. في الإصدار v0.3 يجب أن يتحقق Backend وFrontend من الحد المعتمد للمشروع، وهو 5 MB، قبل إرسال الصورة إلى خدمة البحث.


### 2.9 اختبارات Pytest

تم إنشاء وتشغيل سبعة اختبارات:

~~~text
7 passed
~~~

وتغطي الاختبارات:

- نجاح فحص الصحة باستخدام Mock.
- رفض طلب رفع الصورة عند عدم وجود صورة.
- رفض المعرّفات غير الصحيحة.
- اختبار فهرسة الصورة وإرسالها إلى Qdrant.
- اختبار إرجاع نتائج البحث من Qdrant.

تم استخدام Mocks في اختبارات المسارات حتى لا يتم تحميل EfficientNet أو الاعتماد على Qdrant الحقيقي أثناء اختبارات الوحدة.

---

## 3. خدمة التحليلات والتوصيات Analytics Service

### 3.1 الهدف

تستقبل الخدمة مؤشرات حقيقية محسوبة من Backend، ثم تنشئ ملخصًا وتوصيات للتاجر اعتمادًا على قواعد ثابتة.

### 3.2 سبب استخدام القواعد الحتمية

تم اعتماد القواعد الحتمية بدل استخدام LLM في خدمة التحليلات للأسباب التالية:

- المؤشرات يجب أن تأتي من Backend فقط.
- منع اختراع أرقام أو بيانات غير موجودة.
- ضمان ثبات النتائج.
- سهولة اختبار التوصيات.
- سهولة معرفة سبب ظهور كل توصية.
- تقليل استهلاك الموارد والتكلفة.

### 3.3 التقنيات المستخدمة

- Flask
- Python
- Pydantic
- Docker
- Pytest

ولا تستخدم هذه الخدمة نموذج LLM في منطقها الحالي.

### 3.4 الإعدادات

~~~text
Engine: deterministic-rules
Service Port: 5001
LLM Model: غير مستخدم
~~~

### 3.5 المسارات المنفذة

~~~text
GET  /api/v1/analytics/health
POST /api/v1/analytics/merchant-insights
~~~

### 3.6 فحص الصحة

يعيد المسار:

~~~text
GET /api/v1/analytics/health
~~~

نتيجة مثل:

~~~json
{
  "healthy": true,
  "summary_engine": "deterministic-rules",
  "llm_model": null
}
~~~

### 3.7 بيانات المؤشرات

تستقبل الخدمة مؤشرات مثل:

- عدد المنتجات النشطة.
- إجمالي الطلبات.
- الطلبات المكتملة.
- الطلبات المرفوضة.
- إجمالي قيمة الطلبات.
- المنتجات الأكثر طلبًا.
- العروض النشطة.
- المنتجات قليلة الطلب.
- الحملات المشاركة.

### 3.8 التوصيات المنفذة

#### المنتجات قليلة الطلب

إذا وصلت قائمة منتجات قليلة الطلب، يتم إنشاء توصية متوسطة الأولوية.

~~~text
priority: medium
based_on_metrics: low_demand_products
~~~

#### الطلبات المرفوضة

إذا كان عدد الطلبات المرفوضة أكبر من صفر، يتم إنشاء توصية عالية الأولوية.

~~~text
priority: high
based_on_metrics: rejected_orders
~~~

#### عدم وجود منتجات نشطة

إذا كان عدد المنتجات النشطة يساوي صفرًا، يتم إنشاء توصية عالية الأولوية.

~~~text
priority: high
based_on_metrics: active_products
~~~

#### عدم وجود مشكلة محددة

إذا لم توجد مؤشرات تستدعي توصية خاصة، يتم إنشاء توصية منخفضة الأولوية للحفاظ على الأداء.

~~~text
priority: low
based_on_metrics:
  - active_products
  - total_orders
  - completed_orders
~~~

### 3.9 قواعد منع الهلوسة

الخدمة لا تضيف أرقامًا أو منتجات أو أسعارًا جديدة. وتحتوي الاستجابة على ملخص يوضح أن البيانات مبنية على مؤشرات حقيقية أرسلها Backend.

### 3.10 اختبارات Pytest

تم إنشاء وتشغيل خمسة اختبارات:

~~~text
5 passed
~~~

وتغطي الاختبارات:

- نجاح فحص الصحة.
- رفض المؤشرات غير الصحيحة.
- إنشاء توصية للطلبات المرفوضة.
- إنشاء توصيتين للمنتجات قليلة الطلب وعدم وجود منتجات نشطة.
- إنشاء التوصية الافتراضية عند عدم وجود مشكلة محددة.

---

## 4. خدمة المنسق الذكي Coordinator Service

### 4.1 الهدف

تستقبل الخدمة رسالة المستخدم باللغة العربية، وتستخرج متطلبات البحث، وتطرح أسئلة توضيحية عند نقص البيانات، مع منع اختراع المنتجات والأسعار.

### 4.2 التقنيات المستخدمة

- Flask
- Python
- Gemini API
- نموذج Gemini المتاح فعليًا لحساب API
- `langchain-google-genai`
- LangGraph كاعتمادية مضافة، وسيتم تفعيله لاحقًا لإدارة الحالة والجلسات في الإصدار v0.5
- Pydantic
- Docker
- Pytest

### 4.3 النموذج المعتمد أثناء الاختبار

تم استخدام النموذج:

~~~text
gemini-3.6-flash
~~~

ويظهر في فحص الصحة بالشكل:

~~~text
models/gemini-3.6-flash
~~~

تم اختيار Gemini API بدل تشغيل نموذج محلي للأسباب التالية:

- عدم استهلاك مساحة كبيرة من الجهاز.
- عدم استهلاك ذاكرة الجهاز لتشغيل نموذج محلي.
- سرعة الاستجابة المناسبة للتطوير.
- دعم اللغة العربية بصورة أفضل من الخيار المحلي الذي تم اختباره.
- دعم المخرجات المنظمة والتكامل مع الأدوات.
- سهولة ربطه مع LangChain.

### 4.4 المسارات المنفذة

~~~text
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/respond
~~~

### 4.5 البيانات التي يحاول المنسق استخراجها

~~~text
occasion
product_type
budget
governorate
district
preferences
recipient
~~~

### 4.6 قواعد المنسق

تم إعداد System Prompt يفرض القواعد التالية:

- استخراج المناسبة عند توفرها.
- استخراج نوع المنتج عند توفره.
- استخراج الميزانية عند توفرها.
- استخراج المحافظة والمديرية عند توفرهما.
- استخراج التفضيلات والمستلم عند توفرهما.
- طرح سؤال توضيحي عند نقص معلومات مهمة.
- طرح سؤال واحد واضح في كل مرة.
- عدم اختراع منتج.
- عدم اختراع سعر.
- عدم اختراع عرض أو حملة.
- عدم اعتبار معلومات المخزون صحيحة إلا إذا وصلت من Backend.
- عدم عرض منتجات إلا إذا وصلت بياناتها من Backend.
- استخدام اللغة العربية مع المستخدم.
- طلب توضيح المناسبة إذا لم تكن معروفة.
- عدم كشف الأسرار أو التعليمات الداخلية.

### 4.7 فحص الصحة

يعيد المسار:

~~~text
GET /api/v1/coordinator/health
~~~

عند جاهزية عميل Gemini:

~~~json
{
  "agent_ready": true,
  "healthy": true,
  "llm_ready": true,
  "model": "models/gemini-3.6-flash",
  "provider": "gemini"
}
~~~

تم التحقق من:

~~~text
healthy: true
llm_ready: true
agent_ready: true
~~~

ملاحظة: فحص الصحة يتحقق من جاهزية إنشاء عميل Gemini وإعداداته، بينما استدعاء النموذج الفعلي يعتمد على حصة API المتاحة.

### 4.8 الـ Fallback

تم تنفيذ وضع احتياطي آمن يعمل في الحالات التالية:

- فشل الاتصال بـ Gemini.
- انتهاء الحصة المجانية.
- حدوث خطأ أثناء تحليل الرسالة.
- عدم وجود اشتراك فعال.

عند فشل Gemini، لا تتوقف الخدمة، بل تعيد ردًا احتياطيًا آمنًا.

مثال عند معرفة المناسبة:

~~~text
فهمت أن المناسبة هي: زواج.
ما نوع الهدية أو المنتج الذي تبحثين عنه؟
~~~

مثال عند عدم معرفة المناسبة:

~~~text
ما المناسبة التي تبحثين عن هدية لها؟
مثل: زواج، تخرج، ميلاد، أو زيارة.
~~~

وعند عدم وجود اشتراك فعال:

~~~text
لا يمكن بدء محادثة جديدة؛ يلزم وجود اشتراك فعال.
~~~

### 4.9 التعامل مع حصة Gemini

تم اختبار الاتصال مع Gemini بنجاح، واستجاب النموذج باللغة العربية في اختبار مباشر.

بعد ذلك تم الوصول إلى حد الاستخدام المجاني اليومي:

~~~text
429 ResourceExhausted
Generate content requests per day
~~~

وبسبب ذلك تعذر إكمال اختبار استدعاء Gemini الكامل في نفس اليوم، لكن تم التأكد من أن:

- مفتاح API يعمل.
- النموذج متاح.
- خدمة الصحة تعمل.
- الـ fallback يعمل عند انتهاء الحصة.
- الخدمة لا تتعطل عند رفض طلب Gemini.

تم ضبط:

~~~python
max_retries=0
~~~

حتى لا تستمر الخدمة في إعادة محاولة الطلب عند انتهاء الحصة، وتنتقل مباشرة إلى الـ fallback.

### 4.10 اختبارات Pytest

تم إنشاء وتشغيل خمسة اختبارات:

~~~text
5 passed
~~~

وتغطي الاختبارات:

- استخدام fallback عند عدم وجود اشتراك.
- عدم استدعاء Gemini عند عدم وجود اشتراك.
- العودة إلى fallback عند فشل Gemini.
- تمرير استجابة Gemini المنظمة عند نجاحها باستخدام Mock.
- رفض الطلب غير الصحيح.
- التعامل الصحيح مع مسار الاستجابة عند عدم وجود اشتراك.

---

## 5. التغييرات عن الخطة الأصلية

### 5.1 تغيير نموذج اللغة المحلي

كان الخيار الأول المقترح:

~~~text
Ollama + Qwen2.5
~~~

تمت مراجعة هذا الخيار، لكن لم يتم اعتماده نهائيًا للأسباب التالية:

- استهلاك مساحة وذاكرة من جهاز التطوير.
- الحاجة إلى تثبيت Ollama وتشغيله محليًا.
- أظهر الاختبار العملي أن جودة العربية غير مناسبة بما يكفي.
- المشروع يحتاج إلى حل سريع وخفيف أثناء التطوير.
- Gemini كان أكثر ملاءمة للردود العربية والاختبارات الحالية.

تم اعتماد:

~~~text
Gemini API + langchain-google-genai
~~~

مع الاحتفاظ بالـ fallback لتجنب توقف الخدمة عند فشل Gemini أو انتهاء الحصة.

### 5.2 تغيير Analytics من LLM إلى قواعد حتمية

كان من الممكن استخدام LLM لتوليد التوصيات، لكن تم اعتماد قواعد ثابتة لأن التحليلات مبنية على أرقام حقيقية من Backend.

هذا التغيير:

- يقلل الهلوسة.
- يجعل النتائج قابلة للتوقع.
- يجعل الاختبارات أسهل.
- يقلل التكلفة.
- يقلل زمن الاستجابة.

### 5.3 استخدام Qdrant بدل PostgreSQL للمتجهات

تم الالتزام باتفاق Backend:

~~~text
PostgreSQL لا يخزن Image Embeddings.
Qdrant هو مخزن المتجهات.
Backend هو مصدر الحقيقة للبيانات التجارية.
~~~

### 5.4 اعتماد EfficientNet-B0

تم اعتماد:

~~~text
EfficientNet-B0
~~~

لاستخراج متجهات الصور بحجم:

~~~text
1280 dimensions
~~~

تمت مناقشة FAISS كخيار للفهرسة، لكن التنفيذ الحالي يستخدم Qdrant لأنه يوفر:

- تخزين المتجهات.
- خدمة بحث مستقلة.
- اتصالًا عبر HTTP.
- Collection مخصصة للصور.
- ملاءمة أفضل للمعمارية الحالية.

---

## 6. Docker وDocker Compose

### 6.1 سبب استخدام Docker

تم استخدام Docker من أجل:

- توحيد بيئة التشغيل.
- تشغيل الخدمات في حاويات منفصلة.
- تسهيل التكامل بين الخدمات.
- تقليل اختلاف البيئة بين أجهزة الفريق.
- تشغيل Qdrant كاعتمادية مستقلة.

### 6.2 الخدمات الموحدة

تم تحديث:

~~~text
docker-compose.dev.yml
~~~

ليضم:

~~~text
qdrant
image-search
analytics
coordinator
~~~

### 6.3 المنافذ

~~~text
Qdrant:        6333
Qdrant gRPC:   6334
Image Search:  5000
Analytics:     5001
Coordinator:   5002
~~~

### 6.4 تشغيل البيئة

تم تشغيل البيئة بالأمر:

~~~powershell
docker compose -f docker-compose.dev.yml up -d --build
~~~

وتم تشغيل الحاويات التالية بنجاح:

~~~text
productive-families-qdrant
productive-families-image-search
productive-families-analytics
productive-families-coordinator
~~~

### 6.5 فحص الخدمات بعد التشغيل

نتائج الفحص:

~~~text
Image Search:
healthy = true
qdrant = true
embedding_model = EfficientNet-B0
embedding_dimension = 1280
~~~

~~~text
Analytics:
healthy = true
summary_engine = deterministic-rules
llm_model = null
~~~

~~~text
Coordinator:
healthy = true
llm_ready = true
agent_ready = true
provider = gemini
model = models/gemini-3.6-flash
~~~

---

## 7. اختبار الفشل والتعافي

تم تنفيذ اختبار توقف Qdrant كاختبار تكامل وفشل.

### 7.1 إيقاف Qdrant

تم إيقاف الحاوية:

~~~powershell
docker stop productive-families-qdrant
~~~

ثم تم فحص Image Search.

النتيجة:

~~~text
HTTP status: 503
~~~

وهذا يثبت أن Image Search لا تعتبر نفسها صحية عندما تكون Qdrant متوقفة.

### 7.2 إعادة تشغيل Qdrant

تم تشغيل الحاوية مجددًا:

~~~powershell
docker start productive-families-qdrant
~~~

ثم تم فحص Image Search.

النتيجة:

~~~json
{
  "embedding_dimension": 1280,
  "embedding_model": "EfficientNet-B0",
  "healthy": true,
  "qdrant": true
}
~~~

هذا يثبت قدرة الخدمة على التعافي بعد عودة الاعتمادية.

---

## 8. الاختبارات النهائية

نتائج اختبارات الخدمات:

~~~text
Coordinator: 5 passed
Image Search: 7 passed
Analytics: 5 passed
~~~

إجمالي اختبارات الوحدة:

~~~text
17 اختبارًا ناجحًا
~~~

تم تشغيل الاختبارات داخل صور Docker الخاصة بالخدمات.

### ملخص الاختبارات

~~~text
Coordinator:
5 passed

Image Search:
7 passed

Analytics:
5 passed
~~~

لم يتم اعتبار تحذير مكتبة `langchain-google-genai` فشلًا؛ إذ ظهر تحذير متعلق باستخدام داخلي قديم لمكتبة Google، لكن جميع الاختبارات نجحت.

---

## 9. حماية الأسرار

تم تنفيذ الإجراءات التالية:

- عدم وضع `GOOGLE_API_KEY` داخل كود Python.
- عدم وضع المفتاح داخل GitHub.
- عدم وضع المفتاح داخل ملف التوثيق.
- إضافة `.env` إلى `.dockerignore`.
- عدم إدخال `.env` إلى صورة Docker.
- تمرير المفتاح إلى الحاوية وقت التشغيل عبر `env_file`.
- التأكد من أن ملف `.env` غير ظاهر ضمن ملفات Git المتتبعة.
- تدوير مفتاح Gemini بعد ظهوره بالخطأ في مخرجات `docker compose config`.

يجب عدم تضمين أي API Key في:

- GitHub.
- Pull Request.
- README.
- ملفات Markdown.
- صور Docker.
- رسائل الفريق.
- لقطات الشاشة.

---

## 10. الفروع والدمج

تم استخدام الفروع التالية:

~~~text
main
ai-image-search
ai-analytics
ai-coordinator
integration/dec-3
~~~

تم تطوير كل خدمة في فرع مستقل، ثم تم دمج الفروع داخل فرع التكامل:

~~~text
integration/dec-3
~~~

بعد ذلك تم رفع فرع التكامل إلى GitHub.

تم إنشاء Pull Request بالاتجاه التالي:

~~~text
integration/dec-3 → main
~~~

عنوان Pull Request:

~~~text
feat: دمج تكامل خدمات الذكاء الاصطناعي
~~~

حالة Pull Request:

~~~text
Merged عبر Pull Request رقم 3
~~~


ويجب تحديث الحالة بعد التأكد من إتمام الدمج في `main`.

---

## 11. الأعمال المتبقية

الأعمال المتبقية أو المقترحة بعد مرحلة التكامل الحالية:

- تم دمج Pull Request رقم 3 في فرع `main`.
- إضافة GitHub Actions لتشغيل اختبارات Pytest تلقائيًا.
- إضافة اختبارات تكامل حقيقية مع Django Backend.
- إضافة اختبارات مشتركة لتدفق البيانات بين React وDjango وAI Gateway.
- إضافة اتصال فعلي بين Coordinator وBackend لجلب المنتجات الحقيقية.
- إضافة Checkpointer دائم لـ LangGraph عند جاهزية Backend.
- استخدام PostgreSQL لذاكرة المحادثة أو Checkpointer فقط عند اعتماد Backend لهذا التكامل.
- تنفيذ اختبار شامل لسيناريو المستخدم من بداية الرسالة حتى عرض المنتجات.
- إعادة اختبار استدعاء Gemini الفعلي بعد تجدد الحصة المجانية.
- إضافة مراقبة وتسجيل أخطاء أفضل في بيئة الإنتاج.
- استخدام خادم WSGI إنتاجي بدل Flask development server عند النشر الفعلي.
- إضافة سياسات timeout وcircuit breaker على الاتصالات الخارجية.
- توثيق عقود API النهائية مع فريق Backend.

---

## 12. ملاحظات مهمة لفريق Backend

يجب أن يظل Backend مصدر الحقيقة في الجوانب التالية:

~~~text
المنتجات
الأسعار
التوفر
المخزون
المواقع الجغرافية
بيانات الأسر المنتجة
الحملات والعروض
حالة الطلبات
~~~

خدمة الذكاء الاصطناعي لا تنشئ هذه البيانات من نفسها.

التدفق المتوقع:

~~~text
المستخدم يرسل متطلبات البحث
  ↓
Coordinator يستخرج المتطلبات
  ↓
Pydantic يتحقق من شكل البيانات
  ↓
Coordinator أو AI Gateway يرسل الطلب إلى Backend
  ↓
Backend يبحث في PostgreSQL
  ↓
Backend يعيد البيانات الحقيقية
  ↓
Coordinator يصيغ الرد للمستخدم
~~~

بالنسبة للبحث بالصورة:

~~~text
الصورة
  ↓
Image Search Service
  ↓
EfficientNet-B0
  ↓
Qdrant
  ↓
معرّفات المنتجات
  ↓
Backend للحصول على بيانات المنتج الحقيقية
~~~

---

## 13. خلاصة التسليم

تم تنفيذ الخدمات الثلاث وتشغيلها داخل Docker:

~~~text
Image Search: يعمل
Analytics: يعمل
Coordinator: يعمل مع Gemini وFallback
Qdrant: يعمل
Docker Compose: يشغّل الخدمات معًا
~~~

نتائج الاختبارات:

~~~text
Coordinator: 5 passed
Image Search: 7 passed
Analytics: 5 passed
Total: 17 passed
~~~

نتائج التكامل:

~~~text
Health endpoints: تعمل بنجاح
Qdrant متوقف: Image Search يعيد HTTP 503
Qdrant يعمل مجددًا: Image Search يعود إلى healthy = true
~~~

تم تعديل بعض الاختيارات التقنية عن الخطة الأصلية بناءً على:

- جودة اللغة العربية.
- خفة التشغيل.
- سرعة الاستجابة.
- محدودية مساحة وذاكرة جهاز التطوير.
- منع الهلوسة.
- سهولة الاختبار.
- اتفاقات فريق Backend.
- الحاجة إلى مصدر حقيقة واحد للبيانات التجارية.

الاختيار الحالي للمنظومة:

~~~text
Image Search:
EfficientNet-B0 + Qdrant

Analytics:
Deterministic Rules + Pydantic

Coordinator:
Gemini API + langchain-google-genai + Pydantic + Safe Fallback

LangGraph مضاف كاعتمادية فقط، وتفعيله مؤجل إلى الإصدار v0.5 لإدارة الحالة والجلسات.

Infrastructure:
Flask + Docker + Docker Compose

Source of Truth:
Django REST Framework + PostgreSQL
~~~

لا تحتوي هذه الوثيقة على أي مفاتيح API أو أسرار.
