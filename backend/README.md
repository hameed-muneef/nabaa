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
