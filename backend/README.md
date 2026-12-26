# خدمة نبع

FastAPI يخدم حزم المناطق من `data/packages`. لا شيء ثقيل يُحسب في مسار الطلب: الاشتقاق في `app/worker/tasks.py` ويستدعي خط الإنتاج نفسه.

| المسار | ما يعيده |
| --- | --- |
| `GET /healthz` | حالة الخدمة، عدد الحزم، وحالة PostGIS إن كان `DATABASE_URL` مضبوطًا |
| `GET /api/v1/packages` | فهرس الحزم مع مصدر كل طبقة وتاريخه وإحصاءاتها |
| `GET /api/v1/packages/{region_id}` | بيانات وصفية لحزمة واحدة |
| `GET /api/v1/packages/{region_id}/download` | ملف الحزمة نفسه، مع `ETag` |

```bash
docker compose up --build
cd backend && python3 -m pytest tests -q   # 6 اختبارات، بلا قاعدة بيانات
```

## مخطط قاعدة البيانات

`backend/sql/schema.sql` ينشئ: `basin`، `well` (الآبار المؤكدة فقط)، `well_staging`
(كل مساهمة قبل المراجعة، ولا تُستخدم في أي حساب)، `region_pack` (بحقول
`resolution_m` و`data_freshness` و`calibration_status` و`cv_metrics` و`confidence_cap`)،
و`calibration_run`، وعرض `well_calibration_set` الذي لا يعرض إلا بئرًا نتيجته معروفة وموثّقة.

```bash
psql "$DATABASE_URL" -f backend/sql/schema.sql
```

## PostGIS: ما صار يعمل فعلًا (2026-12-26)

قبل هذا التاريخ كان المخطط في `backend/sql/schema.sql` مكتوبًا وغير منفَّذ: المساهمات
في ملف JSON، والحزم تُقرأ من `index.json`، ولا صف واحد في `region_pack`.

الآن:

| المسار | ما يفعله |
| --- | --- |
| `app/pgschema.py` | يطبّق `sql/schema.sql` مرة واحدة ثم الترحيلات المرقّمة في `sql/migrations/`، ويسجّل كل ترحيل في `schema_migration` |
| `app/pgstore.py` | متجر الآبار على PostGIS: مساهمة → `well_staging` بهندسة Point، وترقية بعد قرار → `well`، والقرب بـ`ST_DWithin` على الكرة لا بحساب في بايثون |
| `app/registry.py` | سجل الحزم: يتحقق من تجزئة الحزمة، ويكتب `region_pack` بحدود هندسية ودقة كل طبقة وتاريخ مصدرها، وينشئ صف `basin` |
| `app/worker/loop.py` | حلقة العامل: تسحب مهمة من `derive_job` بـ`FOR UPDATE SKIP LOCKED`، تنزّل مربع الارتفاع، تبني الحزمة بخط الإنتاج، تسجّلها |

المتجر يُختار صراحةً: `NABAA_STORE=postgis` مع `DATABASE_URL`. الافتراضي ملف JSON كي
تعمل الاختبارات بلا قاعدة بيانات. `/healthz` يقول أي متجر يعمل وعدد المساهمات
والآبار والمناطق المسجّلة، فلا يُخمَّن.

### نقاط جديدة

| الطلب | ما يعيده |
| --- | --- |
| `GET /api/v1/regions` | المناطق المسجّلة في PostGIS، مع التجزئة والحالة والدقة |
| `GET /api/v1/regions/{region_id}` | المنطقة الحالية وحدها |
| `POST /api/v1/admin/packages/{region_id}/register` | يسجّل حزمة مبنية على القرص (رمز إداري) |
| `POST /api/v1/admin/derive` | يضع مهمة بناء في الطابور ويعيد `jobId` |
| `GET /api/v1/derive/{job_id}` | حالة المهمة ونتيجتها وتجزئة حزمتها |

### تشغيل محلي بلا Docker

PostgreSQL 16 + PostGIS 3.5 من conda-forge، بلا صلاحيات جذر:

```bash
micromamba create -y -p ./pgenv -c conda-forge postgresql=16 postgis
mkdir -p ./pgenv/share/postgresql/extension
for f in ./pgenv/share/extension/*; do ln -sf "$f" ./pgenv/share/postgresql/extension/; done
umask 077 && initdb -D /tmp/pgdata -U nabaa --locale=C
./pgenv/bin/pg_ctl -D /tmp/pgdata -l pg.log -o "-k /tmp/pgsock -p 5433 -c listen_addresses=127.0.0.1" start
createdb -h 127.0.0.1 -p 5433 -U nabaa nabaa
```

المخطط لا يُنفَّذ يدويًا: أول `publish` أو أول طلب يطبّقه عبر `pgschema`.

### اختبارات PostGIS

```bash
NABAA_TEST_DATABASE_URL=postgresql://nabaa@127.0.0.1:5433/nabaa \
  python3 -m pytest backend/tests/test_postgis.py -q     # 11 اختبارًا
```

بلا هذا المتغير تُتخطّى (11 skipped)، وتبقى 33 اختبارًا تعمل بلا قاعدة.
