-- 0003: طابور الاشتقاق بمعاملاته.
-- الجدول كان يُنشأ في db.py داخل الخدمة بنسخة ثانية من المخطط، فلم يوجد في
-- schema.sql أبدًا. أي قاعدة بُنيت من schema.sql وحده لم يكن فيها derive_job،
-- وأي قاعدة بُنيت من db.py كان فيها جدول اسمه region_package لا region_pack.
-- هنا يصبح الجدول جزءًا من المخطط الواحد، ومعه ما تحتاجه المهمة فعلًا:
-- معاملاتها (أي مربع وأي نافذة) ونتيجتها وتجزئة حزمتها.

CREATE TABLE IF NOT EXISTS derive_job (
    id          bigserial PRIMARY KEY,
    region_id   text NOT NULL,
    status      text NOT NULL DEFAULT 'queued',
    created_at  timestamptz NOT NULL DEFAULT now(),
    started_at  timestamptz,
    finished_at timestamptz,
    error       text
);

ALTER TABLE derive_job
    ADD COLUMN IF NOT EXISTS params           jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS result           jsonb,
    ADD COLUMN IF NOT EXISTS package_checksum text,
    ADD COLUMN IF NOT EXISTS attempts         integer NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS derive_job_status_idx ON derive_job (status, created_at);
