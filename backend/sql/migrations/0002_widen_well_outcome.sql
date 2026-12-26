-- 0002: النتيجة في التطبيق ستّ لا ثلاث.
-- التطبيق يرسل success و weak و dry و dried_later و salty و unknown،
-- والمخطط الأول عرّف ثلاثة فقط، فكان أي سجل "ضعيف" أو "جف لاحقًا" أو "مالح"
-- يُرفض عند الكتابة في قاعدة البيانات بينما يُقبل في متجر الملفات. اختلاف صامت
-- بين مسارين لنفس الطلب.
-- ALTER TYPE ... ADD VALUE يعمل خارج كتلة معاملة، فالمشغّل ينفّذ الترحيلات
-- بوضع autocommit.

ALTER TYPE well_outcome ADD VALUE IF NOT EXISTS 'weak';
ALTER TYPE well_outcome ADD VALUE IF NOT EXISTS 'dried_later';
ALTER TYPE well_outcome ADD VALUE IF NOT EXISTS 'salty';
