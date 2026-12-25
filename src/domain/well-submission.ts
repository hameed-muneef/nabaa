/**
 * مساهمة بئر: التحقق قبل الطابور، والرسائل بالعربية كما يراها المستخدم.
 * القاعدة: بلا إحداثيات أو بلا حالة لا شيء يدخل الطابور أصلًا.
 *
 * الحقول هنا هي حقول المواصفات: سنة الحفر، العمق الكلي، المنسوب الساكن وتاريخ قياسه،
 * الإنتاجية، نوع الصخور، الملوحة، الحالة، ومصدر المعلومة.
 */

export type WellOutcome = 'success' | 'weak' | 'dry' | 'dried_later' | 'salty';

/** الحالات الأربع التي يراها المستخدم، و«مالح» القديمة تبقى مقبولة. */
export const OUTCOME_LABELS: Record<WellOutcome, string> = {
  success: 'منتجة',
  weak: 'ضعيفة',
  dry: 'جافة',
  dried_later: 'جفت لاحقًا',
  salty: 'مالحة',
};

export const INFORMATION_SOURCE_LABELS = {
  owner: 'صاحب البئر',
  driller: 'الحفّار',
  engineer: 'مهندس مياه',
  field_visit: 'زيارة ميدانية',
  document: 'مستند أو تقرير',
  other: 'مصدر آخر',
  unknown: 'غير معروف',
} as const;

export type InformationSource = keyof typeof INFORMATION_SOURCE_LABELS;

export const COORDINATE_TYPE_LABELS = {
  measured_gps: 'قياس GPS',
  read_from_map: 'قراءة من خريطة',
  reported_text: 'وصف نصي',
  unknown: 'غير معروف',
} as const;

export type CoordinateType = keyof typeof COORDINATE_TYPE_LABELS;

export const ROCK_TYPES = [
  'حجر جيري (مجموعة عمران)',
  'بازلت',
  'توف بركاني',
  'رواسب وادية (غرين ورمل)',
  'صخور رسوبية مختلطة',
  'جرانيت أو صخور متحولة',
  'غير معروف',
] as const;

export interface WellSubmissionDraft {
  readonly outcome: WellOutcome | null;
  readonly lat: number | null;
  readonly lon: number | null;
  readonly accuracyM: number | null;
  readonly depthM: number | null;
  readonly waterDepthM: number | null;
  readonly waterLevelDate: string | null;
  readonly yieldLps: number | null;
  readonly rockType: string | null;
  readonly informationSource: InformationSource | null;
  readonly drilledOn: string | null;
  readonly note: string;
  readonly contributorRef: string | null;
  /** كيف أُخذ الموقع. لا يُخترع: يُترك فارغًا إن لم يُعرف. */
  readonly coordinateType?: string | null;
}

export interface ValidatedSubmission extends Omit<WellSubmissionDraft, 'outcome'> {
  readonly outcome: WellOutcome;
}

export type ValidationResult =
  | { readonly ok: true; readonly value: ValidatedSubmission }
  | { readonly ok: false; readonly errors: readonly string[] };

function positiveOrNull(value: number | null): number | null {
  return value !== null && Number.isFinite(value) && value > 0 ? value : null;
}

/** الإنتاجية تقبل الصفر: بئر بلا إنتاج رقم حقيقي لا فراغ. */
function nonNegativeOrNull(value: number | null): number | null {
  return value !== null && Number.isFinite(value) && value >= 0 ? value : null;
}

const DATE_PATTERN = /^\d{4}(-\d{2}(-\d{2})?)?$/;

export function validateSubmission(draft: WellSubmissionDraft): ValidationResult {
  const errors: string[] = [];

  if (!draft.outcome) {
    errors.push('اختر حالة البئر: منتجة، ضعيفة، جافة، أو جفت لاحقًا.');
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
    errors.push('منسوب الماء أعمق من عمق الحفر: راجع الرقمين.');
  }
  if (draft.drilledOn && !DATE_PATTERN.test(draft.drilledOn)) {
    errors.push('تاريخ الحفر يُكتب سنة أو سنة-شهر أو سنة-شهر-يوم.');
  }
  if (draft.waterLevelDate && !DATE_PATTERN.test(draft.waterLevelDate)) {
    errors.push('تاريخ قياس المنسوب يُكتب سنة أو سنة-شهر أو سنة-شهر-يوم.');
  }
  if (draft.waterDepthM !== null && !draft.waterLevelDate) {
    errors.push('مع منسوب الماء لا بد من تاريخ قياسه، وإلا صار رقمًا بلا زمن.');
  }
  if (draft.yieldLps !== null && (draft.yieldLps < 0 || draft.yieldLps > 200)) {
    errors.push('الإنتاجية باللتر/ثانية خارج المدى المعقول (0 إلى 200).');
  }
  if (draft.outcome === 'dry' && draft.waterDepthM !== null) {
    errors.push('بئر جافة لا يكون لها منسوب ماء. احذف المنسوب أو صحّح الحالة.');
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
      waterLevelDate: draft.waterLevelDate,
      yieldLps: nonNegativeOrNull(draft.yieldLps),
      rockType: draft.rockType,
      informationSource: draft.informationSource,
      drilledOn: draft.drilledOn,
      note: draft.note.trim(),
      contributorRef: draft.contributorRef,
      coordinateType: draft.coordinateType ?? null,
    },
  };
}
