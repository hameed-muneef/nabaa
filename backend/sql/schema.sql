-- مخطط PostGIS لنبع: الآبار، منطقة الاستقبال (staging)، وحزم المناطق.
-- يُنفَّذ مرة واحدة على قاعدة فيها امتداد PostGIS:
--   psql "$DATABASE_URL" -f backend/sql/schema.sql
-- كل ما هنا بنيوي فقط: لا بيانات مُصنَّعة، ولا صفوف تُدخل من هذا الملف.

CREATE EXTENSION IF NOT EXISTS postgis;

-- ---------------------------------------------------------------------------
-- 1. الحوض والمنطقة: ما تُبنى عليه الحزم والمعايرة.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS basin (
    basin_id      text PRIMARY KEY,          -- مثال: amran_khamir_kharif_banisuraim
    name_ar       text NOT NULL,
    name_en       text,
    governorate   text,
    districts     text[] NOT NULL DEFAULT '{}',
    geom          geometry(MultiPolygon, 4326) NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS basin_geom_idx ON basin USING GIST (geom);

-- ---------------------------------------------------------------------------
-- 2. الآبار المؤكدة: ما يُعاير عليه، ولا شيء غيره.
--    كل صف هنا مرّ بمراجعة بشرية: verified_by و verified_at ليسا اختياريين.
-- ---------------------------------------------------------------------------
CREATE TYPE well_outcome AS ENUM ('success', 'dry', 'unknown');
CREATE TYPE well_verification AS ENUM ('claim', 'witnessed', 'documented');

CREATE TABLE IF NOT EXISTS well (
    id                bigserial PRIMARY KEY,
    basin_id          text NOT NULL REFERENCES basin(basin_id) ON DELETE RESTRICT,
    geom              geometry(Point, 4326) NOT NULL,
    outcome           well_outcome NOT NULL DEFAULT 'unknown',
    verification      well_verification NOT NULL DEFAULT 'claim',
    depth_m           numeric(6, 1),
    static_level_m    numeric(6, 1),
    yield_lps         numeric(6, 2),
    salinity_ppm      integer,
    drilled_on        date,
    host_lithology    text,
    notes             text,
    source            text NOT NULL,          -- من أين جاء السجل: مساهمة، مسح، تقرير
    source_ref        text,
    verified_by       text NOT NULL,          -- معرّف من راجع السجل
    verified_at       timestamptz NOT NULL DEFAULT now(),
    created_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT well_verified_needs_outcome
        CHECK (outcome <> 'unknown' OR verification = 'claim')
);
CREATE INDEX IF NOT EXISTS well_geom_idx ON well USING GIST (geom);
CREATE INDEX IF NOT EXISTS well_basin_idx ON well (basin_id);

-- ---------------------------------------------------------------------------
-- 3. منطقة الاستقبال: كل مساهمة تصل هنا أولًا، ولا تدخل well قبل المراجعة.
--    لا شيء في هذا الجدول يُستخدم في أي حساب أو حزمة أو معايرة.
-- ---------------------------------------------------------------------------
CREATE TYPE staging_status AS ENUM ('pending', 'verified', 'rejected');

CREATE TABLE IF NOT EXISTS well_staging (
    id                bigserial PRIMARY KEY,
    basin_id          text REFERENCES basin(basin_id) ON DELETE SET NULL,
    geom              geometry(Point, 4326) NOT NULL,
    claimed_outcome   well_outcome NOT NULL DEFAULT 'unknown',
    depth_m           numeric(6, 1),
    static_level_m    numeric(6, 1),
    yield_lps         numeric(6, 2),
    drilled_on        date,
    host_lithology    text,
    notes             text,
    photo_url         text,
    contributor_ref   text,                   -- معرّف المتطوع، لا رقم هاتفه
    coordinate_type   text NOT NULL DEFAULT 'unknown',  -- measured_gps | read_from_map | reported_text
    elevation_m       numeric(7, 2),
    source            text,                   -- من أبلغ: اسم أو جهة
    device_hint       text,
    status            staging_status NOT NULL DEFAULT 'pending',
    reviewer          text,
    reviewed_at       timestamptz,
    review_note       text,
    promoted_well_id  bigint REFERENCES well(id) ON DELETE SET NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS well_staging_geom_idx ON well_staging USING GIST (geom);
CREATE INDEX IF NOT EXISTS well_staging_status_idx ON well_staging (status);

-- ---------------------------------------------------------------------------
-- 4. حزم المناطق: ما يخدمه الـAPI ويحمّله التطبيق.
-- ---------------------------------------------------------------------------
CREATE TYPE calibration_status AS ENUM ('uncalibrated', 'calibrated', 'insufficient_wells');

CREATE TABLE IF NOT EXISTS region_pack (
    region_id          text PRIMARY KEY,       -- مثال: amran_khamir_kharif_banisuraim
    basin_id           text REFERENCES basin(basin_id) ON DELETE SET NULL,
    region_name_ar     text NOT NULL,
    system             text NOT NULL,
    package_version    text NOT NULL,
    schema_version     integer NOT NULL DEFAULT 1,
    checksum           text NOT NULL,
    bytes              bigint NOT NULL,
    built_at           timestamptz NOT NULL,
    resolution_m       jsonb NOT NULL DEFAULT '{}'::jsonb,   -- دقة كل طبقة بالأمتار
    data_freshness     jsonb NOT NULL DEFAULT '{}'::jsonb,   -- تاريخ مصدر كل طبقة
    calibration_status calibration_status NOT NULL DEFAULT 'uncalibrated',
    cv_metrics         jsonb,                                 -- نتائج التحقق المتقاطع
    confidence_cap     text NOT NULL DEFAULT 'low',           -- low | medium | high
    wells_used         integer NOT NULL DEFAULT 0,
    bbox               geometry(Polygon, 4326) NOT NULL,
    storage_path       text NOT NULL,
    is_current         boolean NOT NULL DEFAULT false,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS region_pack_basin_idx ON region_pack (basin_id, is_current);
CREATE INDEX IF NOT EXISTS region_pack_bbox_idx ON region_pack USING GIST (bbox);

-- حزمة واحدة حالية لكل منطقة: لا يصبح القديم «الحالي» بالخطأ.
CREATE UNIQUE INDEX IF NOT EXISTS region_pack_one_current
    ON region_pack (region_id) WHERE is_current;

-- ---------------------------------------------------------------------------
-- 5. سجل المعايرة: كل تشغيل يُحفظ بنتيجته، والنتيجة الفارغة نتيجة مشروعة.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS calibration_run (
    id                bigserial PRIMARY KEY,
    basin_id          text NOT NULL REFERENCES basin(basin_id) ON DELETE CASCADE,
    ran_at            timestamptz NOT NULL DEFAULT now(),
    wells_total       integer NOT NULL,
    wells_success     integer NOT NULL,
    wells_dry         integer NOT NULL,
    folds             integer NOT NULL DEFAULT 0,
    status            calibration_status NOT NULL,
    metrics           jsonb,                  -- precision/recall/auc فقط إن أمكن حسابها
    weights           jsonb,                  -- أوزان الطبقات إن أمكن اشتقاقها
    confidence_cap    text NOT NULL DEFAULT 'low',
    note_ar           text NOT NULL
);
CREATE INDEX IF NOT EXISTS calibration_run_basin_idx ON calibration_run (basin_id, ran_at DESC);

-- ---------------------------------------------------------------------------
-- 6. عرض مساعد: الآبار الصالحة للمعايرة فقط (نتيجة معروفة + موثّقة).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW well_calibration_set AS
SELECT w.*
FROM well w
WHERE w.outcome IN ('success', 'dry')
  AND w.verification IN ('witnessed', 'documented');
