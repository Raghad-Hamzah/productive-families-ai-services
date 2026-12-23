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
GET  /health
GET  /api/v1/coordinator/health
POST /api/v1/coordinator/chat
POST /api/v1/coordinator/plan
POST /api/v1/coordinator/swap
POST /api/v1/coordinator/respond
```

عند ضبط `AI_INTERNAL_TOKEN`، تتطلب مسارات `chat` و`plan` و`swap` و`respond` تمرير الترويسة `X-Internal-Service-Key` وإلا تعيد `401 unauthorized`، بينما يبقى مسارا `/health` و`/api/v1/coordinator/health` متاحين لفحوص الجاهزية.

## فحص الصحة

يعيد كل من:

```text
GET /health
GET /api/v1/coordinator/health
```

حالة المنسق الهجين (`hybrid-constraint-orchestrator-v1`) والاتصال بـ Gemini. مثال:

```json
{
  "healthy": true,
  "service": "coordinator-service",
  "engine": "hybrid-constraint-orchestrator-v1",
  "llm_ready": true,
  "agent_ready": true,
  "provider": "gemini",
  "model": "models/gemini-2.5-flash"
}
```

يعمل محرك التخطيط والاستبدال (`plan` / `swap`) حتى دون تهيئة `GOOGLE_API_KEY` (`llm_ready: false` مع `healthy: true`)، بينما يعيد `/api/v1/coordinator/health` الحالة `503` برسالة عامة آمنة (`reason: "service_unavailable"`) عند فشل فحص عميل Gemini المفعّل.

## المرحلة الأولى بلس: المحادثة الطبيعية والتنسيق التلقائي (`POST /api/v1/coordinator/chat`)

يوفّر المسار تجربة محادثة تفاعلية **Gemini-first** (`temperature=0.6`) ثم يستدعي محرك التخطيط تلقائيًا عند جاهزية الطلب:

### مدخلات الطلب
- `message`: رسالة العميل الحالية كما هي (لا يشترط وجود `budget` أو `occasion`).
- `history`: آخر رسائل المحادثة (`[{"role": "user" | "assistant", "content": "..."}]`).
- `context` *(اختياري)*: السياق المجمّع (`occasion`, `budget`, `currency`, `target_location`, `preferences`, `excluded_product_ids`).
- `active_categories` و`candidates`: التصنيفات الفعالة وقائمة المنتجات المرشحة الحقيقية من Backend.

### مخرجات الاستجابة (`200 OK`)
```json
{
  "action": "chat",
  "reply": "رد طبيعي ودود من المنسق...",
  "extracted_context": {
    "occasion": "خطوبة",
    "budget": null,
    "currency": null,
    "preferences": ["ورد"],
    "governorate_name": null,
    "district_name": null,
    "wants_reset_occasion": false
  },
  "plan": null,
  "source": "gemini"
}
```
- في حالة التحية أو الاستفسار أو النقاش التدريجي: `action = "chat"` و`plan = null` مع رد طبيعي من Gemini (`source = "gemini"`).
- عند وضوح المناسبة/الطلب + الميزانية والعملة (`SAR` أو `YER`): يستدعي تلقائيًا محرك التخطيط على `candidates` الحقيقية ويعيد `action = "plan"` وبداخله كائن `plan` الكامل.
- يتراجع إلى `source = "fallback"` فقط عند تعذر الاتصال بـ Gemini مع بقاء الحماية ضد حقن الأوامر وتسريب الأسرار والهلوسة.

## المرحلة الأولى: تخطيط المناسبة والاستبدال الذكي (`plan` / `swap`)

### 1. تخطيط باقة المناسبة (`POST /api/v1/coordinator/plan`)
- يستقبل `occasion` و`message` و`budget` و`currency` (`SAR`/`YER`) و`target_location` (`governorate_id`, `district_id`, `latitude`, `longitude`) و`preferences` و`active_categories` و`candidates`.
- يستخدم طبقة فهم هجينة عبر `Gemini` (`with_structured_output` بمهلة قصيرة) لتحويل الوصف الحر إلى خانات ديناميكية متوافقة مع `active_categories` ومرادفات باللهجة اليمنية والسعودية وملخص ترحيبي طبيعي (`planning_mode: "hybrid-gemini+solver"`), ويتراجع تلقائيًا عند تعذر النموذج إلى المحرك الخوارزمي المرن مع مطابقة جزئية وتشابه أحرف (`planning_mode: "constraint-solver-fallback"`).
- يحترم طلبات العناصر المحددة (مثل «أريد قهوة ومكسرات» أو «فستان كروشيه») دون فرض خانات هدايا قسرية، بينما يفكّك المناسبات العامة إلى 2–4 خانات متكاملة.
- يحل مسألة التحسين متعدد الأهداف مع التزام صارم بأن `sum(effective_price) <= budget`، وتفضيل التكتل المكاني وتقليل المسافة البينية بين المتاجر المختارة (`same_district` > `same_governorate` > `other` + `Haversine`) مع الاستفادة من العروض النشطة.
- يلتزم حتميًا بقائمة `candidates` القادمة من Backend ولا يخترع أي `product_id` أو سعر أو عملة، ويوضح أي خانات ناقصة في `unfilled_slots` مع السبب.

### 2. الاستبدال الذكي (`POST /api/v1/coordinator/swap`)
- يستقبل `target_product_id` و`excluded_product_ids` و`category_id` و`remaining_budget` و`currency` و`target_location` و`candidates`.
- يستبعد المنتجات المرفوضة والمنتهية المخزون (`quantity <= 0`) أو التي تتجاوز `remaining_budget`، ويفضل نفس التصنيف ثم الترتيب الجغرافي والعروض، ويعيد حتى `3` بدائل في `alternatives`.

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

تغطي الاختبارات (`65 passed`) عقود المحادثة التفاعلية الكاملة (`/chat`) والتخطيط الهجين عبر Gemini والـ fallback والتشابه المرن وعزل الخانات المخصصة والتكتل الجغرافي والاستبدال الذكي (`/health`, `/plan`, `/swap`) إلى جانب عقود `v0.4` (جاهزية البحث والعملة، صد حقن الأوامر ومنع تسريب الأسرار وتثبيت رسائل الرفض الأمني، تصفية `candidate_products` ومنع الهلوسة، تعدد الأدوار، الاشتراك غير الفعال، التزامن، والحماية الداخلية).

## الأعمال المؤجلة (`v0.5`)

- الربط الحي مع Django Backend لتمرير `candidate_products` وحفظ الجلسات الدائمة.
- تحديث حزمة Gemini لاحقًا لإزالة تحذير تقادم `google.generativeai`.
