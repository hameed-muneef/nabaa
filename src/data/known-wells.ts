/**
 * الآبار المعروفة قرب نقطة: حقائق من ملفنا، لا توقع.
 *
 * مصدران مختلفان تمامًا، ولا يُخلطان:
 * - سجلات ميدانية (بلاغات فاتح): لها نتيجة وعمق حفر، لكنها غير مراجعة، وتأتي من الخادم.
 * - طبقة الآبار المرجعية في الحزمة: لها منسوب في آبار أنتجت ماءً، ولا نتيجة ولا عمق حفر.
 *
 * القاعدة الحاكمة: لا رقم عمق يُعرض إلا إذا كان السجل على مسافة آمنة. رقم يخطئ بـ800 م
 * يبدو موثوقًا، وهو أسوأ من لا رقم.
 */

import { distanceMeters, type GeoPoint, type RegionPackage, type ReferenceWell } from '../data/package-format';
import { apiBase } from '../data/outbox';

/** أقصى مسافة يُعرض عندها منسوب من طبقة الآبار المرجعية. */
export const REFERENCE_DEPTH_SAFETY_M = 1000;

/** أقل عدد سجلات ميدانية بعمق ونتيجة قبل أن نقول جملة عن البقعة. */
export const MIN_RECORDS_FOR_STATEMENT = 3;

export interface NearbyFieldRecord {
  readonly id: number;
  readonly lat: number;
  readonly lon: number;
  readonly outcome: string;
  readonly depth_m: number | null;
  readonly drilled_on: string | null;
  readonly source: string | null;
  readonly coordinate_type: string;
  readonly status: string;
  readonly distance_m: number;
}

const WELLS_CACHE_KEY = 'nabaa.wells.cache.v1';

export interface WellsCacheEntry {
  readonly at: string;
  readonly rows: readonly NearbyFieldRecord[];
}

/**
 * آخر قائمة آبار وصلت من الخادم، محفوظة على الجهاز.
 * وجودها يعني أن الطبقة تعمل بلا شبكة؛ ويجب أن يُقال إنها محفوظة ومتى، فلا تُقرأ كحاضر.
 */
export function saveWellsCache(rows: readonly NearbyFieldRecord[]): void {
  try {
    localStorage.setItem(WELLS_CACHE_KEY, JSON.stringify({ at: new Date().toISOString(), rows }));
  } catch {
    // التخزين ممتلئ أو ممنوع: العمل يستمر بلا ذاكرة، ولا يُدّعى أنها محفوظة.
  }
}

export function loadWellsCache(): WellsCacheEntry | null {
  try {
    const raw = localStorage.getItem(WELLS_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<WellsCacheEntry>;
    if (typeof parsed?.at !== 'string' || !Array.isArray(parsed.rows)) return null;
    return { at: parsed.at, rows: parsed.rows as readonly NearbyFieldRecord[] };
  } catch {
    return null;
  }
}

/** يقرأ السجلات الميدانية القريبة. يعيد null إن تعذّر الوصول، ولا يخترع شيئًا. */
export async function fetchNearbyFieldRecords(
  point: GeoPoint,
  radiusKm = 5,
  base = apiBase(),
  fetchImpl: typeof fetch = fetch,
): Promise<readonly NearbyFieldRecord[] | null> {
  if (!base) return null;
  const url = `${base}/api/v1/wells/nearby?lat=${point.lat}&lon=${point.lon}&radius_km=${radiusKm}`;
  try {
    const response = await fetchImpl(url);
    if (!response.ok) return null;
    const body = (await response.json()) as { records?: unknown };
    return Array.isArray(body.records) ? (body.records as NearbyFieldRecord[]) : null;
  } catch {
    return null;
  }
}

/**
 * ما تقوله السجلات المحلية عن العمق، محسوبًا من أرقامها لا مكتوبًا يدويًا.
 * يُعاد كأرقام منفصلة كي تُعزل الأرقام في اتجاه LTR عند العرض، فلا ينقلب ترتيبها.
 */
export type LocalDepthFinding =
  | {
      readonly kind: 'separated';
      readonly total: number;
      readonly dryCount: number;
      readonly successCount: number;
      readonly deepestDry: number;
      readonly shallowestSuccess: number;
    }
  | {
      readonly kind: 'mixed';
      readonly total: number;
      readonly dryCount: number;
      readonly successCount: number;
      readonly deepestDry: number;
      readonly shallowestSuccess: number;
    }
  | { readonly kind: 'one-sided'; readonly total: number; readonly outcome: string };

export function localDepthFinding(records: readonly NearbyFieldRecord[]): LocalDepthFinding | null {
  const withDepth = records.filter((record) => typeof record.depth_m === 'number');
  if (withDepth.length < MIN_RECORDS_FOR_STATEMENT) return null;
  const dry = withDepth.filter((record) => record.outcome === 'dry');
  const success = withDepth.filter((record) => record.outcome === 'success');
  if (dry.length === 0 || success.length === 0) {
    return {
      kind: 'one-sided',
      total: withDepth.length,
      outcome: dry.length > 0 ? 'dry' : 'success',
    };
  }
  const deepestDry = Math.max(...dry.map((record) => record.depth_m as number));
  const shallowestSuccess = Math.min(...success.map((record) => record.depth_m as number));
  return {
    kind: deepestDry < shallowestSuccess ? 'separated' : 'mixed',
    total: withDepth.length,
    dryCount: dry.length,
    successCount: success.length,
    deepestDry,
    shallowestSuccess,
  };
}

export interface NearestReferenceWell {
  readonly well: ReferenceWell;
  readonly distanceM: number;
}

/** أقرب بئر في الطبقة المرجعية يحمل منسوبًا. الطبقة لا تحمل منسوبًا في كل صف. */
export function nearestReferenceWellWithLevel(
  pkg: RegionPackage,
  point: GeoPoint,
): NearestReferenceWell | null {
  const points = pkg.payload.wellsReference?.points ?? [];
  let best: NearestReferenceWell | null = null;
  for (const well of points) {
    if (well.waterLevelM === null) continue;
    const distanceM = distanceMeters(point, { lat: well.lat, lon: well.lon });
    if (!best || distanceM < best.distanceM) best = { well, distanceM };
  }
  return best;
}

export type ReferenceDepth =
  | { readonly kind: 'known'; readonly depthM: number; readonly distanceM: number; readonly year: string }
  | { readonly kind: 'unknown'; readonly nearestDistanceM: number | null };

/**
 * منسوب الماء من الطبقة المرجعية، بشرط المسافة الآمنة. خارجها: غير معروف، بصراحة.
 */
export function referenceDepth(pkg: RegionPackage, point: GeoPoint): ReferenceDepth {
  const nearest = nearestReferenceWellWithLevel(pkg, point);
  if (!nearest) return { kind: 'unknown', nearestDistanceM: null };
  if (nearest.distanceM > REFERENCE_DEPTH_SAFETY_M) {
    return { kind: 'unknown', nearestDistanceM: nearest.distanceM };
  }
  return {
    kind: 'known',
    depthM: nearest.well.waterLevelM as number,
    distanceM: nearest.distanceM,
    year: pkg.payload.wellsReference?.sourceDate ?? '',
  };
}
