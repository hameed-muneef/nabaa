-- 0005: الحزمة تصير نسخة مؤرَّخة، ولها توقيع.
--
-- قبل هذا الترحيل: region_pack مفتاحه region_id، فكل نشر يمسح السابق. والحزمة
-- المنشورة منتج مؤرَّخ: من حمّل نسخة أمس يجب أن يبقى قادرًا على تحميلها والتحقق
-- منها. هنا يصبح لكل (منطقة، إصدار) صف، ولكل (منطقة، تجزئة) صف واحد، ويبقى
-- مؤشر واحد للحالية لكل منطقة عبر الفهرس الجزئي القائم.
--
-- والتوقيع: التجزئة تكشف التلف لا المصدر. عمودا signature وsigner_key_id
-- يجعلان السجل يقول من وقّع وبأي مفتاح، والتحقق ممكن بلا المفتاح الخاص.

ALTER TABLE region_pack RENAME TO region_package;

-- المفتاح الأساسي القديم على region_id يمنع أكثر من نسخة، فيُرفع ويحل محله معرّف صف.
ALTER TABLE region_package DROP CONSTRAINT IF EXISTS region_pack_pkey;
ALTER TABLE region_package ADD COLUMN IF NOT EXISTS id bigserial PRIMARY KEY;

ALTER TABLE region_package
    ADD COLUMN IF NOT EXISTS signature         text,
    ADD COLUMN IF NOT EXISTS signer_key_id     text,
    ADD COLUMN IF NOT EXISTS signer_public_key text,
    ADD COLUMN IF NOT EXISTS registered_at  timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS superseded_at  timestamptz;

-- إصدار واحد لكل منطقة، وتجزئة واحدة لكل منطقة: إعادة نشر نفس الملف ليست نسخة جديدة.
ALTER TABLE region_package
    ADD CONSTRAINT region_package_version_unique UNIQUE (region_id, package_version);
ALTER TABLE region_package
    ADD CONSTRAINT region_package_checksum_unique UNIQUE (region_id, checksum);

-- الفهرس الجزئي القديم (region_pack_one_current) بقي باسمه بعد إعادة التسمية،
-- ويضمن ألا تصبح نسختان "حالية" لنفس المنطقة في اللحظة نفسها.
ALTER INDEX IF EXISTS region_pack_one_current RENAME TO region_package_one_current;

CREATE INDEX IF NOT EXISTS region_package_region_built_idx
    ON region_package (region_id, built_at DESC);
