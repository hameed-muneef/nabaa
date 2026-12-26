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
