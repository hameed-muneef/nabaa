/**
 * الآبار المعتمدة: ما دخل الحساب فعلاً.
 *
 * لا يدخل الحساب إلا بئر مرّ بمراجعة المشرف. البلاغات في الانتظار تُعرض للناس لكنها
 * لا تغيّر درجة ولا ثقة. والثقة هنا محور مستقل: قرب البئر وحداثة قياسه، لا أكثر.
 */

import { distanceMeters, type GeoPoint } from '../data/package-format';

export interface ApprovedWell {
  readonly id: number;
  readonly lat: number;
  readonly lon: number;
  readonly outcome: string;
  readonly depthM: number | null;
  readonly waterDepthM: number | null;
  readonly waterLevelDate: string | null;
  readonly reviewedAt: string | null;
}

export type WellsConfidence = 'none' | 'low' | 'medium' | 'high';

export interface WellsConfidenceResult {
  readonly level: WellsConfidence;
  readonly nearest: ApprovedWell | null;
  readonly nearestDistanceM: number | null;
  readonly ageYears: number | null;
  readonly reason: string;
}

/** سنوات منذ تاريخ (سنة أو سنة-شهر أو سنة-شهر-يوم). null إن لم يكن التاريخ صالحًا. */
export function yearsSince(date: string | null, now: Date): number | null {
  if (!date) return null;
  const year = Number(date.slice(0, 4));
  if (!Number.isFinite(year) || year < 1900) return null;
  return Math.max(0, now.getFullYear() - year);
}

/**
 * ثقة الآبار: المسافة والحداثة معًا.
 * داخل 1 كم وقياس حديث (≤5 سنوات) → عالية. داخل 3 كم و≤10 سنوات → متوسطة.
 * داخل 5 كم → منخفضة. وإلا → لا آبار، ولا تُرفع الثقة الكلية بذلك أبدًا.
 */
export function wellsConfidenceFor(
  point: GeoPoint,
  wells: readonly ApprovedWell[],
  now: Date = new Date(),
): WellsConfidenceResult {
  let nearest: ApprovedWell | null = null;
  let nearestDistanceM: number | null = null;
  for (const well of wells) {
    const distance = distanceMeters(point, { lat: well.lat, lon: well.lon });
    if (nearestDistanceM === null || distance < nearestDistanceM) {
      nearest = well;
      nearestDistanceM = distance;
    }
  }
  if (!nearest || nearestDistanceM === null) {
    return {
      level: 'none',
      nearest: null,
      nearestDistanceM: null,
      ageYears: null,
      reason: 'لا بئر معتمد في النظام بعد، فالثقة في هذا الموضع لا تستند إلى أي بئر.',
    };
  }
  const age = yearsSince(nearest.waterLevelDate ?? null, now);
  const fresh = age === null ? false : age <= 5;
  const stale = age === null ? true : age > 10;

  let level: WellsConfidence = 'low';
  if (nearestDistanceM <= 1000 && fresh) level = 'high';
  else if (nearestDistanceM <= 3000 && !stale) level = 'medium';
  else if (nearestDistanceM > 5000) level = 'low';

  const distanceText = nearestDistanceM >= 1000
    ? `${(nearestDistanceM / 1000).toFixed(1)} كم`
    : `${Math.round(nearestDistanceM)} م`;
  const ageText = age === null ? 'بلا تاريخ قياس' : `قياس عمره ${age} سنة`;
  const reason =
    nearestDistanceM > 5000
      ? `أقرب بئر معتمد على ${distanceText}، وهذه مسافة لا تُبنى عليها ثقة.`
      : `أقرب بئر معتمد على ${distanceText}، ${ageText}.`;
  return { level, nearest, nearestDistanceM, ageYears: age, reason };
}
