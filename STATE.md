# حالة تشغيل 2026-12-26 — الخادم وخط الحزم

آخر تحديث: 2026-12-26 03:45 EET. كل رقم هنا من تشغيل فعلي، لا من وصف.

## ما بُني في هذه الجلسة

| الملف | ما هو |
| --- | --- |
| `backend/app/pgschema.py` | مشغّل المخطط: `sql/schema.sql` مرة، ثم الترحيلات المرقّمة، مع جدول `schema_migration` |
| `backend/sql/migrations/0001..0004` | حقول المساهمة الناقصة، توسيع `well_outcome` إلى ست نتائج، جدول `derive_job` بمعاملاته، و`coordinate_type`/`elevation_m` في `well` |
| `backend/app/pgstore.py` | متجر الآبار على PostGIS، بنفس واجهة `FileStore`، والقرب بـ`ST_DWithin` |
| `backend/app/registry.py` | سجل الحزم في `region_pack`: تحقق تجزئة، حدود هندسية، دقة وتاريخ لكل طبقة |
| `backend/app/worker/loop.py` | حلقة العامل: `derive_job` → تنزيل مربع → بناء → تسجيل |
| `pipeline/nabaa_pipeline/publish.py` | نشر الحزمة في السجل، بلا نسخة ثانية من منطق التجزئة |
| `backend/tests/test_postgis.py` | 11 اختبارًا على PostGIS حقيقي |

## ما شُغّل فعلًا

1. PostgreSQL 16.10 + PostGIS 3.5.0 (conda-forge) على 127.0.0.1:5433، بلا جذر.
2. `schema.sql` + أربعة ترحيلات طُبّقت على قاعدة فارغة: ست جداول وعرض واحد.
3. `fetch` نزّل مربعين حقيقيين من AWS: `N15E044` (14,256,170 بايت) و`N15E043`
   (15,543,841 بايت).
4. `build` أنتج `ye-highlands-01`: 40,000 خلية، ارتفاع 2,171–3,011 م، انحدار أقصى
   39.8°، تجزئة `3804039b…`, 600,066 بايت.
5. `publish` سجّلها: `region_pack` بمساحة 475 كم²، `calibration_status =
   insufficient_wells`، 135 بئرًا في السجل، و`basin` أُنشئ.
6. الخدمة على PostGIS: `/healthz` يقول `store: postgis` و`postgis 3.5`، ومساهمة →
   ترقية بتصحيح (300 → 320 فعّال) → `well`، ورفض يخرج من طبقة الخريطة، و`nearby`
   بمسافة PostGIS، وتنزيل الحزمة يطابق تجزئة السجل.
7. طابور: `POST /api/v1/admin/derive` لـ`amran-west-01` → العامل نزّل `N15E043`،
   بنى حزمة 523,376 بايت، سجّلها، والمهمة `done` في 6.7 ثانية.
8. التطبيق: بناء كامل (tsc + vite)، 106 اختبارًا تمر، والخريطة والشاشة الرئيسية
   تعرضان الحزمتين الحقيقيتين (لقطات في مرفقات التقرير).

## أرقام تُقرأ

- اختبارات: 33 خلفية بلا قاعدة (+11 متخطاة)، 44 مع قاعدة، 106 واجهة.
- بناء متطابق بايتًا ببايت عند تثبيت `--built-at` (تحقق بـ`cmp`).
- خط الإنتاج كامل من الشبكة إلى حزمة: 4.4 ثانية لنافذة 0.2°.

## ما لا يزال ناقصًا

- لا تاريخ للحزم في السجل (`region_pack` مفتاحه `region_id`).
- لا توقيع رقمي للحزمة.
- لا مصادقة على المساهمة العامة (الإدارة فقط).
- العامل بلا إعادة محاولة ولا مهلة قصوى للمهمة.
- لم يُنشر شيء، ولا اختير مستضيف، ولم يتغيّر وصول المستودع.

## كيف يُعاد

```bash
# قاعدة
micromamba create -y -p ./pgenv -c conda-forge postgresql=16 postgis
# (انظر backend/README.md للخطوات كاملة، ومنها ربط مجلد الامتدادات)

# السلسلة
PYTHONPATH=pipeline python3 -m nabaa_pipeline.cli fetch --tile N15E044 --out data/dem
PYTHONPATH=pipeline python3 -m nabaa_pipeline.cli build --tile N15E044 --out data/packages
PYTHONPATH=pipeline DATABASE_URL=... python3 -m nabaa_pipeline.cli publish --region-id ye-highlands-01

# الخدمة والعامل
DATABASE_URL=... NABAA_STORE=postgis NABAA_ADMIN_TOKEN=dev-token \
  python3 -m uvicorn app.main:app --app-dir backend --port 8000
PYTHONPATH=backend DATABASE_URL=... python3 -m app.worker.loop
```

---

# إضافات 2026-12-26 (الجلسة الثانية): التصلّب والتحضير للنشر

## 1. إصدارات الحزم

`region_pack` كان مفتاحه `region_id`، فكل نشر يمسح سابقه. صار الجدول
`region_package` بمعرّف صف، وقيد `UNIQUE (region_id, package_version)`، وقيد
`UNIQUE (region_id, checksum)`، ومؤشر جزئي واحد على `is_current` لكل منطقة.
الصف القديم يبقى، ويُعلَّم `superseded_at`، وملفه المؤرشف في
`data/packages/history/<region>/<version>.nabaa.json`.

الثمن في المخطط: جدول واحد أوسع بدل صف واحد لكل منطقة، وقيدان فريدان إضافيان،
وكل استعلام "الحالية" يحتاج `WHERE is_current` (أو دالة `registry.current`).
المكسب: النسخة القديمة قابلة للتحميل والتحقق بعد النشر الجديد.

`GET /api/v1/regions/{id}/packages` يسرد الإصدارات.
`GET /api/v1/regions/{id}/packages/{id|version|YYYY-MM-DD|current}/download` يخدم نسخة بعينها.

## 2. توقيع الحزم

Ed25519 على تجزئة الحمولة (`sha256` بصيغة hex). كل صف يحمل `signature` و
`signer_key_id` و`signer_public_key`. التحقق على التسجيل (تحقق ذاتي + مطابقة
`NABAA_TRUSTED_KEY_ID` إن ضُبط) وعلى التنزيل (تجزئة الملف + التوقيع). ملف لا
يطابق ما نُشر لا يُرسل: 409.

المفتاح: `NABAA_SIGNING_KEY_FILE` (0600) أو `NABAA_SIGNING_KEY` (base64 لـ32 بايت).
لا مفتاح ← لا تسجيل، برسالة صريحة لا بمفتاح صامت.

## 3. الطابور: إعادة ومهلة وفشل نهائي

`attempts` و`max_attempts` (3) و`timeout_seconds` (900) و`next_attempt_at` و
`last_error`. الفشل يعيد بمهلة 30 ثانية × مربع المحاولة، وبعد آخر محاولة يصبح
`failed` نهائيًا مع خطئه. مهمة بقي عاملها ميتًا في منتصفها (running أطول من ضعف
المهلة) تُعاد إلى الطابور أو تُعلَّم failed.

## 4. مفتاح التطبيق على المساهمة

`X-App-Key` مقابل `NABAA_APP_KEY`. في وضع PostGIS (النشر) إلزامي، وإن غاب فالمساهمة
معطَّلة 503 لا مفتوحة. في وضع الملفات (تطوير واختبار) مفتوح، و`/healthz` يقول
`contributeAuth: open-dev` بصراحة. لا نظام حسابات، ولا تسجيل مستخدمين.

## 5. بايتات الحزمة في القاعدة

`region_package.content bytea`. على مستضيف بلا قرص مشترك بين الخدمة والعامل، ملف
يكتبه العامل لا يراه الـweb. التنزيل يقرأ الملف إن وُجد وإلا الصف. الحزمة نصف ميغابايت.

## 6. التحضير لـRender (لم يُنشر شيء)

`render.yaml` يصف: قاعدة `nabaa-db` (PostgreSQL 16، frankfurt)، خدمة `nabaa-api`
(Docker، healthCheckPath `/healthz`، preDeployCommand `python -m app.migrate`)،
وعامل `nabaa-worker` (`python -m app.worker.loop`، حلقة دائمة بلا وسائط).

الواجهة تُبنى في نفس الصورة (مرحلة node) وتُخدم من نفس الأصل على `/`، فلا CORS
ولا نطاق ثانٍ. التطبيق hash routing، فلا يحتاج rewrite.

### قائمة النشر لمن يبدأ من الصفر

1. **فاتح وحده**: إنشاء حساب Render وإدخال بطاقة. لا أحد غيره يفعل هذه الخطوة.
2. إنشاء Blueprint من `render.yaml` (أو الخدمات الثلاث يدويًا بنفس الأسماء).
3. توليد مفتاح توقيع محليًا: `python -m app.signing` غير موجود كسكربت؛ استخدم
   `signing.generate_key_file(path)` مرة واحدة، وخذ `key_id` المطبوع.
4. في Render: `NABAA_SIGNING_KEY` = محتوى الملف (base64)، و`NABAA_TRUSTED_KEY_ID` = المعرّف.
   `NABAA_ADMIN_TOKEN` و`NABAA_APP_KEY` يولّدهما Render.
5. أول نشر: `preDeployCommand` يطبّق `CREATE EXTENSION postgis` ثم كل الجداول.
   لا تفعل شيئًا يدويًا في قاعدة البيانات.
6. تحقق: `GET /healthz` يقول `store: postgis` و`postgis 3.x`، و`GET /api/v1/signing-key`
   يعيد نفس `keyId`.
7. ارفع أول حزمة من العامل: `POST /api/v1/admin/derive` بمفتاح الإدارة، ثم تابع
   `GET /api/v1/derive/{id}` حتى `done`، ثم `GET /api/v1/regions`.

### ما يكلّف مالًا (قرار فاتح)

خطة القاعدة (basic-256mb مقابل free التي تنتهي صلاحيتها)، وخطة الخدمة والعامل
(starter). لا أرقام هنا لأن الأسعار تتغيّر، ولا أُثبت رقمًا لم أقرأه اليوم.

### ما لا يزال ناقصًا بعد هذه الجلسة

- لا تاريخ للمفتاح: تغيير مفتاح التوقيع يترك صفوفًا موقّعة بمفتاح قديم، والتحقق
  يستخدم المفتاح المخزّن في الصف لا المفتاح الحالي. مقبول الآن، ويحتاج خطة تدوير.
- لا مصادقة على `/api/v1/admin/*` غير الرمز الواحد، ولا سجل تدقيق.
- لا اختبار تكامل حقيقي على Docker (الصورة لم تُبنَ هنا: لا docker في هذه البيئة).
- لا نسخ احتياطي، ولا سياسة احتفاظ، ولا مراقبة.

---

# مفتاح التوقيع: ما يُفعل بالضبط، وما لا يُفعل أبدًا

## لماذا لا يُحفظ في الـvault

الـvault يحفظ بطاقات ودخولًا وعناوين وأرقامًا وSSN وتأمينًا صحيًا، ولا يعيد قيمة
سرّية إلى أي عملية. لا يوجد مسار من سرّ في الـvault إلى عملية توقيع محلية: من
يوقّع يحتاج البايتات، والـvault لا يعطيها. فمفتاح التوقيع لا يعيش هناك، وأي محاولة
لذلك ستنتهي بمفتاح لا يستطيع أحد استخدامه. يُقال هذا مرة واحدة هنا كي لا يُجرَّب ثانية.

## توليد المفتاح (مرة واحدة، عند إنشاء الحساب)

```bash
python3 - <<'EOF'
import base64, hashlib, os
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

key = Ed25519PrivateKey.generate()
seed = key.private_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PrivateFormat.Raw,
    encryption_algorithm=serialization.NoEncryption(),
)
print("NABAA_SIGNING_KEY =", base64.b64encode(seed).decode())
print("NABAA_TRUSTED_KEY_ID =", hashlib.sha256(key.public_key().public_bytes_raw()).hexdigest()[:16])
EOF
```

- `NABAA_SIGNING_KEY` ← القيمة الأولى (البذرة، 32 بايت base64). سرّ في Render، مرة واحدة.
- `NABAA_TRUSTED_KEY_ID` ← القيمة الثانية (16 حرفًا). ليست سرًّا، لكنها تُضبط معه.
- **النصف الخاص لا يُودَع في المستودع ولا يُلصق في محادثة ولا يُكتب في STATE.md.**
  يُدخل مباشرة في حقل السرّ في Render ثم يُمحى من الحافظة.
- بعد التوليد، تحقق: `GET /api/v1/signing-key` يجب أن يعيد نفس `keyId`.

## ما أثبته الفحص المحلي بدل بناء الصورة (لا docker في هذه البيئة)

1. كل مسار COPY في Dockerfile موجود في الشجرة بالمسار نفسه، بما فيها مدخلات مرحلة
   node (package.json، package-lock.json، index.html، vite.config.ts، tsconfig.json،
   src، public، scripts) ونسخة dist إلى /app/dist.
2. بناء الواجهة بمجموعة مدخلات مرحلة node وحدها ينتج dist فيه assets وpackages،
   وindex.html يطلب `./assets/...` لأن `base: './'`، وهو ما يعمل مع hash routing.
3. بيئة نظيفة من requirements.txt: 18 استيرادًا تمر، ومنها cryptography 43.0.3.
4. `python -m app.migrate` على قاعدة حقيقية: postgis 3.5، سبعة ترحيلات مسجّلة.
   و`python -m app.worker.loop` بلا وسائط سحب مهمة حقيقية وأتمّها إلى done بحزمة
   موقّعة، واستمر يعمل (لم يخرج).
5. NABAA_STATIC_DIR في الصورة = /app/dist، و/ يخدم index.html، و/assets و/packages
   تعمل، و/healthz ما زال يذهب إلى الـAPI لا إلى الملفات.

**الشيء الوحيد الذي يثبته أول بناء على Render ولا يمكن إثباته هنا: بناء الصورة
نفسها** (طبقات node وpython، تثبيت الحزم داخل الصورة، ونسخ dist بين المرحلتين).

## حزمة حوض صنعاء — 27 ديسمبر 2026

الحزمة التي تُشحن كافتراضي، وهي الأولى التي فيها نتيجة آبار وسطح من النموذج.

- الملف: `public/packages/sanaa-basin-01.nabaa.json` (وبنسخته في `data/packages/`).
- التجزئة: `5b5aaa46ac9dfcff59e70c51eb01cf161a14937184e651e1cf873b592bca2827`، 2,806,466 بايت.
- الحدود: 43.98–44.56 شرقًا، 15.09–15.789897 شمالًا. الشبكة 387×467 خلية.
- خلية الحزمة كما في الملف: 0.001498708° (وليست 0.0015 بالضبط: العرض 0.58° لا يقسم
  على 0.0015 قسمة تامة، والشمال قُصّ 0.0001° بدل أن تُعلن أرضًا لم تُقرأ).
- الطبقات ودقتها الأصلية: `potential` 0.005 (سطح النموذج)، `slope` و`relief` و
  `terrain-hazard` 0.001498708 (شبكة الحزمة). لا طبقة `geology` منفصلة: لا قصّ
  GLiM لهذه المنطقة، والصخر يدخل عبر سطح النموذج.
- الآبار: 5,180 نقطة محفورة محلولة (1,358 جاف و3,822 عامل) من 14,100 سجلًا في
  الملف؛ استُبعد 1 خارج الحدود، و5,043 بلا علم المعدل، و3,876 من غير المحفور.
- سطح الدرجة: `refit_logistic`، ستة عوامل، معاملات معيارية، تقاطع 1.2370،
  0 خلية بلا قيمة من 180,729، قطعا الرتبة 33.3333 و66.6667.
- البناء:
  `python -m nabaa_pipeline.cli build --tile N15E043 --west 43.98 --south 15.09
  --east 44.56 --north 15.79 --width 387 --height 467 --region-id sanaa-basin-01
  --wells-csv <register.csv> --score-csv <score.csv> --score-instrument refit_logistic
  --score-factors rainfall,seasonality,elevation,slope,lineament_density,rock
  --score-weights ... --score-sidecar <manifest.json> --built-at 2026-12-27T00:00:00Z`
- النافذة تعبر خط 44° شرقًا، فتُقرأ من ملفَي ارتفاع (N15E043 وN15E044) ملحومين
  (`nabaa_pipeline.hgt.mosaic`)؛ قراءة ملف واحد ثم قصّ نافذة خارجه كانت ستعطي
  أعمدة من المكان الخطأ بلا تنبيه.
- الحفظ المسبق: حزمة واحدة فقط (هذه)، في `vite.config.ts` عبر
  `VITE_DEFAULT_PACKAGE_FILE`. بقية المناطق تُجلب عند فتحها وتُحفظ بالتراكم.
- **الحزمة تشحن السطح، ولا تشحن مدخلاته.** لا طبقة `geology` فيها، والصخر يدخل
  عبر سطح النموذج. فالطبقات الأربع والآبار لا تعيد إنتاج الدرجة: من يحاول إعادة
  بنائها من الحزمة وحدها سيحصل على شيء معقول وخاطئ. إعادة البناء الصحيحة تحتاج
  راسترات العوامل الستة من المصدر، والمانيفست يحمل التعيير والأوزان لهذا الغرض.

### الحزم المشحونة قبل `nativeResolutionDeg`: هُجّرت ولم تُعَد بناءً

`ye-highlands-01` و`amran_khamir_kharif_banisuraim` و`amran-west-01` و`ye-demo-01`
حُملت قبل أن يصير الحقل إلزاميًا. أُضيف لكل طبقة عند خلية حزمتها، وأُعيد حساب
التجزئة، وأُعيد توليد المانيفست من الحزمة. **لم تتغيّر قيمة واحدة في أي طبقة،
ولم تُعَد اشتقاقًا.** من يقرأ هذه الحزم على أنها أُعيد بناؤها سيفترض أن طبقاتها
اشتُقّت من جديد، وهي لم تُشتق. تجزئاتها بعد الهجرة: `ye-highlands-01`
3e8af8ca826d1756…، `amran_khamir_kharif_banisuraim` 3666c7a5004ac6a1…،
`amran-west-01` 5ee3cd40a0f83580….

## طبقة صنف الصخر (rock-class) — 27 ديسمبر 2026

مصدرها GLiM v1.0 عبر شبكة 500 م سلّمها النموذج، ورمزها الصحيح يُعاين بأقرب جار
على شبكة الحزمة (استيفاء بين صنفين كان سينتج صنفًا ثالثًا لم يقله أحد).

- الحزم: `sanaa-basin-01` (8 أصناف) و`amran_khamir_kharif_banisuraim` (5 أصناف).
- التغطية: صفر خلية حزمة خارج شبكة الأصناف في الحزمة، وفي عمران كذلك؛ ولا رمز 0
  («لا مضلع GLiM») في أي منهما.
- التربيط (`rockClasses`) يُشحن في الحزمة والمانيفست: رمز ← صنف ← اسم عربي
  وإنجليزي. التطبيق لا يثبّت اسمًا في شيفرته.
- الطبقة تُعلن `classKind: "lithological-group"`: مجموعة صخرية عريضة لا تكوين
  مسمّى. GLiM بمقياس 1:3,750,000 يقول «صخور رسوبية كربوناتية» ولا يقول «حجر
  عمران الجيري».
- `nativeResolutionDeg` 0.005 لكلتيهما، لأن المصدر 500 م وشبكة الحزمة أدق.
- **المعاينة هنا أقرب جار لا ثنائية، وهذا مقصود:** الاستيفاء بين صنفين يخترع
  صنفًا ثالثًا لم يرسمه أحد. سطح الدرجة يُعاين ثنائيًا لأنه قيمة متصلة، والصنف
  الصخري يُعاين بأقرب جار لأنه رمز. لهذا تحمل طبقتان في الحزمة نفسها طريقتَي
  معاينة مختلفتين.
- حارس: رمز خارج التربيط يُبطل البناء، وطبقة بلا `classKind` تُبطل البناء،
  وتربيط بلا طبقة يُبطل البناء.
- حزمة عمران: الطبقة أُضيفت إلى الحزمة القائمة (`migrate.add_rock_class`) ولم
  تُعَد بناءً؛ بقية طبقاتها كما هي حرفًا بحرف. تجزئتها الآن 9f5af2b675730382….

### نطاقات الحجب (terrain-hazard) كما بُنيت

`terrain_hazard` في `derive.py`: انحدار ≥ 20° → 2 (حجب)، ≥ 12° → 1 (تحذير)،
وإلا 0. العتبتان اختياريتان لنا لا من مصدر خارجي: 12° حيث يصير الوصول بالمركبة
والصرف أصعب، و20° حيث يحتاج تجهيز موقع الحفر إلى هندسة. الطبقة تضاريسية فقط،
وليست هبوطًا أرضيًا ولا خطرًا جيولوجيًا.
