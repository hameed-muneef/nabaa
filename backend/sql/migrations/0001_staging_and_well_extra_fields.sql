-- 0001: الحقول التي يرسلها التطبيق ولم يكن لها عمود في المخطط الأول.
-- بلا هذه الأعمدة كانت المساهمة تُقصّ عند الكتابة: تاريخ منسوب الماء ونوع الصخر
-- ومصدر المعلومة والملوحة وسجل التصحيحات. صمتٌ يكتب سجلًا ناقصًا بلا أن يشتكي أحد.
-- كلها IF NOT EXISTS فإعادة التنفيذ آمنة.

ALTER TABLE well_staging
    ADD COLUMN IF NOT EXISTS water_level_date   date,
    ADD COLUMN IF NOT EXISTS rock_type          text,
    ADD COLUMN IF NOT EXISTS information_source text,
    ADD COLUMN IF NOT EXISTS salinity_tds_ec    numeric(8, 2),
    ADD COLUMN IF NOT EXISTS salinity_note      text,
    ADD COLUMN IF NOT EXISTS corrections        jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS updated_at         timestamptz;

ALTER TABLE well
    ADD COLUMN IF NOT EXISTS water_level_date   date,
    ADD COLUMN IF NOT EXISTS rock_type          text,
    ADD COLUMN IF NOT EXISTS information_source text,
    ADD COLUMN IF NOT EXISTS salinity_tds_ec    numeric(8, 2),
    ADD COLUMN IF NOT EXISTS salinity_note      text,
    ADD COLUMN IF NOT EXISTS corrections        jsonb NOT NULL DEFAULT '[]'::jsonb;
