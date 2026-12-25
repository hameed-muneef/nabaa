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
