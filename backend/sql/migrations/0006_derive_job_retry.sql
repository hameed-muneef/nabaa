-- 0006: سياسة إعادة المحاولة والمهلة لمهام الاشتقاق.
-- قبل هذا الترحيل: مهمة تفشل تبقى failed بلا إعادة، ومهمة يعملها عامل يموت تبقى
-- running إلى الأبد، ولا مهلة قصوى لعملية قد تعلّق. الطابور بلا سياسة ليس طابورًا،
-- بل قائمة انتظار بلا نهاية.

ALTER TABLE derive_job
    ADD COLUMN IF NOT EXISTS max_attempts    integer NOT NULL DEFAULT 3,
    ADD COLUMN IF NOT EXISTS next_attempt_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS timeout_seconds integer NOT NULL DEFAULT 900,
    ADD COLUMN IF NOT EXISTS last_error      text;

-- الفشل النهائي حالة صريحة، لا صف يبقى queued لأنه لا أحد يعرف ماذا يفعل به.
CREATE INDEX IF NOT EXISTS derive_job_ready_idx ON derive_job (status, next_attempt_at);
