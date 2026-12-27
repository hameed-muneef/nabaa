# قراءة ملف الملوحة `national-water-quality.nwq.json`

الملف ليس طبقة ولا GeoJSON: رأسه نصوص، وثلاثة مصفوفات أرقام مشحونة base64.
كل الأرقام little-endian. لا يحتاج فكّه إلى مكتبة غير `base64` و`struct`.

## الرأس

`limits` و`dropped` و`notes` نصوص وأعداد تُقرأ كما هي. و`dropped.constantWells`
يعلن الآبار التي أُسقطت بقاعدة الثبات، فلا يُظن أن الفرق في العدّ خطأ.

## المصفوفات

| المفتاح | الحجم لكل عنصر | العدد | المجموع |
| --- | --- | --- | --- |
| `lonE5` | int32، خط الطول × 100,000 | 42,577 بئرًا | 170,308 بايت |
| `latE5` | int32، عرض الطول × 100,000 | 42,577 بئرًا | 170,308 بايت |
| `readingCount` | uint16، عدد قراءات البئر | 42,577 بئرًا | 85,154 بايت |
| `readings` | 5 بايت لكل قراءة | 55,147 قراءة | 275,735 بايت |

سجل القراءة خمسة بايتات لا غير، ولهذا لا يقبل القسمة على 2 أو 4:

| الإزاحة | النوع | المعنى |
| --- | --- | --- |
| 0 | uint16 | مؤشّر البئر (فهرس في `lonE5`/`latE5`) |
| 2 | uint16 | التوصيل الكهربائي، ميكروسيمنز/سم |
| 4 | uint8 | السنة − 1900 |

القراءات مرتّبة بمؤشّر البئر، فقراءات البئر شريحة متصلة تبدأ عند
`sum(readingCount[0:well])`.

## فكّها في عشرين سطرًا

```python
import base64, json, struct

payload = json.load(open("national-water-quality.nwq.json", encoding="utf-8"))
arrays = payload["arrays"]
raw = base64.b64decode(arrays["readings"])
lon = struct.unpack(f"<{len(base64.b64decode(arrays['lonE5'])) // 4}i",
                    base64.b64decode(arrays["lonE5"]))
lat = struct.unpack(f"<{len(base64.b64decode(arrays['latE5'])) // 4}i",
                    base64.b64decode(arrays["latE5"]))
counts = struct.unpack(f"<{len(base64.b64decode(arrays['readingCount'])) // 2}H",
                       base64.b64decode(arrays["readingCount"]))

start = 0
for well, count in enumerate(counts):
    for index in range(start, start + count):
        well_index, ec, year_offset = struct.unpack_from("<HHB", raw, index * 5)
        assert well_index == well
        yield lat[well] / 1e5, lon[well] / 1e5, ec, year_offset + 1900
    start += count
```

## ما يجب أن يُتحقق منه بعد الفكّ

- `len(lon) == len(lat) == len(counts) == limits.wellCount`.
- `sum(counts) == len(raw) // 5 == limits.readingCount`.
- آخر `well_index` في القراءات يساوي `wellCount - 1`، فلا قراءة بلا بئر.
- لا قراءة بسنة أقل من 1900 ولا أكبر من 2155.

القراءة الخاطئة الشائعة: قراءة السجل أربعة بايتات (مؤشّر وتوصيل) وإسقاط بايت
السنة، فينزاح كل ما بعده ويُنسب كل قراءة إلى بئر آخر. هذا ينتج أرقامًا معقولة
ومواقع خطأ، ولا يظهر إلا بمقارنة `sum(counts)` بعدد البايتات.

## الفحص في أمر واحد

```bash
python pipeline/validate_nwq.py            # على الملف المشحون
python pipeline/validate_nwq.py --file /tmp/other.nwq.json --boundaries /tmp/yem_adm1.geojson
```

يخرج `PASS` أو أسطر `FAIL` ورمز خروج غير صفري. الفحوص:

1. بايتات القراءات = 5 × `readingCount` بالضبط.
2. كل قراءة تقع في شريحة بئرها: `wellIndex` يزيد بمقدار واحد عند حدود الشرائح.
3. لا مؤشّر بئر خارج المدى، ولا سنة خارج 1900..2155.
4. عدد الآبار ذات القراءات = `wellCount`، ومجموع `readingCount` = `readingCount`.
5. عدد الآبار الحديثة من المصفوفات = `recentWellCount`.
6. مكانيًا: مستطيل الآبار الحديثة يحتوي مستطيل المحافظة التي تحمل أكثرها.

الفحص المكاني شبكة ثانية لا الأولى: قراءة أربعة بايتات على هذا الملف تُنتج
مستطيلًا **أوسع** لا أضيق (42.83..49.16 شرقًا مقابل 42.88..45.55)، فلا يسقطها.
الذي يسقطها هو الفحص 1 و2، ولهذا هما الأولان.
