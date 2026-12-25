/**
 * مساهمة بئر: التحقق قبل الطابور، والرسائل بالعربية كما يراها المستخدم.
 * القاعدة: بلا إحداثيات أو بلا نتيجة لا شيء يدخل الطابور أصلًا.
 */

export type WellOutcome = 'success' | 'dry' | 'salty';

export const OUTCOME_LABELS: Record<WellOutcome, string> = {
  success: 'نجح',
  dry: 'جاف',
  salty: 'مالح',
};

export interface WellSubmissionDraft {
  readonly outcome: WellOutcome | null;
  readonly lat: number | null;
  readonly lon: number | null;
  readonly accuracyM: number | null;
  readonly depthM: number | null;
  readonly waterDepthM: number | null;
  readonly drilledOn: string | null;
  readonly note: string;
  readonly contributorRef: string | null;
}

export interface ValidatedSubmission {
  readonly outcome: WellOutcome;
  readonly lat: number;
  readonly lon: number;
  readonly accuracyM: number | null;
  readonly depthM: number | null;
  readonly waterDepthM: number | null;
  readonly drilledOn: string | null;
  readonly note: string | null;
  readonly contributorRef: string | null;
}

export type ValidationResult =
  | { readonly ok: true; readonly value: ValidatedSubmission }
  | { readonly ok: false; readonly errors: readonly string[] };

function positiveOrNull(value: number | null): number | null {
  return value !== null && Number.isFinite(value) && value > 0 ? value : null;
}

export function validateSubmission(draft: WellSubmissionDraft): ValidationResult {
  const errors: string[] = [];

  if (!draft.outcome) {
    errors.push('اختر نتيجة البئر: نجح أو جاف أو مالح.');
  }
  if (draft.lat === null || draft.lon === null) {
    errors.push('لا يمكن حفظ بئر بلا موقع. خذ الموقع من الهاتف أو أدخل الإحداثيات.');
  } else {
    if (draft.lat < -90 || draft.lat > 90) errors.push('خط العرض خارج النطاق المسموح.');
    if (draft.lon < -180 || draft.lon > 180) errors.push('خط الطول خارج النطاق المسموح.');
  }
  if (draft.accuracyM !== null && (draft.accuracyM < 0 || draft.accuracyM > 10_000)) {
    errors.push('دقة الموقع غير معقولة، أعد أخذ الموقع.');
  }
  if (draft.waterDepthM !== null && draft.depthM !== null && draft.waterDepthM > draft.depthM) {
    errors.push('عمق الماء أكبر من عمق الحفر: راجع الرقمين.');
  }
  if (draft.drilledOn && !/^\d{4}(-\d{2}(-\d{2})?)?$/.test(draft.drilledOn)) {
    errors.push('تاريخ الحفر يُكتب سنة أو سنة-شهر أو سنة-شهر-يوم.');
  }

  if (errors.length > 0 || !draft.outcome || draft.lat === null || draft.lon === null) {
    return { ok: false, errors };
  }

  return {
    ok: true,
    value: {
      outcome: draft.outcome,
      lat: draft.lat,
      lon: draft.lon,
      accuracyM: positiveOrNull(draft.accuracyM),
      depthM: positiveOrNull(draft.depthM),
      waterDepthM: positiveOrNull(draft.waterDepthM),
      drilledOn: draft.drilledOn || null,
      note: draft.note.trim() === '' ? null : draft.note.trim(),
      contributorRef: draft.contributorRef || null,
    },
  };
}
