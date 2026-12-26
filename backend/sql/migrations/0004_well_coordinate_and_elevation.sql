-- 0004: كيف حُصل على إحداثي البئر المعتمد، وعلى أي ارتفاع حُفر.
-- منطقة الاستقبال تسأل عن الاثنين (coordinate_type وelevation_m)، وجدول الآبار
-- المعتمدة لم يكن فيهما عمود. فكانت الترقية تفشل عند أول بئر، أو — لو حُذف
-- الحقلان — يبقى في السجل المعتمد بئر لا يُعرف أقيست إحداثياته أم قُرئت من خريطة.

ALTER TABLE well
    ADD COLUMN IF NOT EXISTS coordinate_type text NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS elevation_m     numeric(7, 2);
