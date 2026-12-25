# خط إنتاج حزم المناطق

```bash
PYTHONPATH=pipeline python3 -m nabaa_pipeline.cli fetch --tile N15E044 --out data/dem
PYTHONPATH=pipeline python3 -m nabaa_pipeline.cli build --tile N15E044 --out data/packages
PYTHONPATH=pipeline python3 -m pytest pipeline/tests -q
```

- `hgt.py` يقرأ ملف ارتفاع SRTM خامًا (`.hgt` أو `.hgt.gz`) ويتحقق من حجمه.
- `derive.py` يشتق الانحدار والفرق الارتفاعي وأولوية الموضع وطبقة الحجب، كلها من الارتفاع وحده.
- `package.py` يكتب الحزمة بصيغة `src/data/package-format.ts` ويحسب التجزئة بنفس طريقة التطبيق.
- `cli.py` ينزّل من AWS Open Data (`elevation-tiles-prod/skadi`) ويبني الحزمة والفهرس.

التجزئة تُحسب على نفس النص في الطرفين: بايثون يكتب `1.0` وJavaScript يكتب `1`، فالتسلسل يُطبَّع قبل الحساب (`serialize` في `package.py`). تحققنا من التطابق بتشغيل `JSON.stringify` في node على الملف الناتج.
