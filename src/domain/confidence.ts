/**
 * قواعد الثقة، مأخوذة حرفيًا من الورقة:
 *   §5.2  «النموذج بلا معايرة محلية هو رأي منمّق» — فلا درجة بلا معايرة، والثقة تُعرض لا الدرجة وحدها.
 *   §7.2  لا درجة في منطقة لا توجد فيها بيانات أساسية؛ الفراغ يظهر كفراغ.
 *   §7.1  الوعد الصادق: «بثقة منخفضة/متوسطة» — فلا ثقة «عالية» في النسخة 0.
 */

export type LayerState = 'available' | 'missing';

export interface LayerStateMap {
  readonly geology: LayerState;
  readonly wells: LayerState;
  readonly grid: LayerState;
}

export type Confidence = 'low' | 'medium' | 'high';

export type SiteEvaluation =
  | { readonly kind: 'refused'; readonly reason: string }
  | {
      readonly kind: 'scored';
      readonly score: number;
      readonly confidence: Confidence;
      readonly reasons: readonly string[];
    };

export interface EvaluationInput {
  readonly layers: LayerStateMap;
  /** هل عُوّرت أوزان النموذج على آبار معروفة النتيجة داخل النظام نفسه؟ (النسخة 1 وما بعدها) */
  readonly calibrated: boolean;
  /** درجة خام من شبكة الأولوية، من 0 إلى 100. */
  readonly rawScore?: number;
}

export const SCORE_MIN = 0;
export const SCORE_MAX = 100;

function clamp(value: number): number {
  if (Number.isNaN(value)) return SCORE_MIN;
  if (value < SCORE_MIN) return SCORE_MIN;
  if (value > SCORE_MAX) return SCORE_MAX;
  return value;
}

export function evaluateSite(input: EvaluationInput): SiteEvaluation {
  const { layers, calibrated, rawScore } = input;

  if (layers.geology === 'missing') {
    return {
      kind: 'refused',
      reason: 'الخريطة الجيولوجية الرقمية غير متاحة لهذه المنطقة، فلا تُحسب درجة.',
    };
  }

  if (layers.wells === 'missing' && !calibrated) {
    return {
      kind: 'refused',
      reason:
        'لا سجل آبار معروف النتيجة داخل هذا النظام، فلا يمكن معايرة أوزان النموذج ولا إعطاء درجة.',
    };
  }

  if (layers.grid === 'missing' || rawScore === undefined) {
    return { kind: 'refused', reason: 'شبكة الأولوية غير مشحونة لهذه المنطقة بعد.' };
  }

  const reasons: string[] = [
    calibrated
      ? 'أوزان النموذج معايرة على آبار معروفة النتيجة داخل هذا النظام.'
      : 'أوزان النموذج غير معايرة محليًا، فالثقة لا تتجاوز «منخفضة».',
  ];

  if (layers.wells === 'missing') {
    reasons.push('لا سجل آبار متاح؛ الحساب قائم على الطبقة الجيولوجية والشبكة فقط.');
  }

  return {
    kind: 'scored',
    score: clamp(Math.round(rawScore)),
    // §7.1: النسخة 0 لا تعد بأكثر من ثقة منخفضة أو متوسطة.
    confidence: calibrated ? 'medium' : 'low',
    reasons,
  };
}
