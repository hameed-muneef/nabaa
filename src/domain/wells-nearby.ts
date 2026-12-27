/**
 * عدّ الآبار حول نقطة، من كتلة الآبار في الحزمة.
 *
 * القواعد التي يفرضها هذا الملف، وهي قواعد البيانات لا العرض:
 * - المحفور وحده يدخل معدل الجفاف، والمهجور والمتقطع والفراغ لا تدخل البسط ولا المقام.
 * - الأنواع لا تُجمع: محفور ومنسوب ومختلط ثلاثة أعداد منفصلة، والرصد خارج عدّ الحفّار.
 * - تبويب العمق يُحسب للمناسيب (bore) وحدها، لأن الإشارة الحقيقية هناك.
 * - ما لا يقع في تبويب عمق واحد يُعدّ خارج التبويبات، لا يُوزَّع.
 */

import type { GeoPoint, RegionPackage, WellsBlock } from '../data/package-format';

export interface DepthBins {
  readonly lt100: number;
  readonly '100-200': number;
  readonly '200-400': number;
  readonly gt400: number;
  readonly unbinned: number;
}

export interface WellsNearby {
  readonly radiusM: number;
  /** عدد المحفورة المحلولة (dry + operating) — مقام المعدل. */
  readonly dugResolved: number;
  /** عدد المحفورة الجافة — بسط المعدل. */
  readonly dugDry: number;
  /** معدل الجفاف بالنسبة المئوية، أو null حين لا محفور محلول في النطاق. */
  readonly dryRate: number | null;
  readonly byType: Readonly<Record<string, number>>;
  readonly boreDepth: DepthBins;
  readonly total: number;
}

const EARTH_M_PER_DEG = 111_320;

function within(radiusM: number, lat: number, lon: number, point: GeoPoint): boolean {
  const dy = (point.lat - lat) * EARTH_M_PER_DEG;
  const dx = (point.lon - lon) * EARTH_M_PER_DEG * Math.cos((lat * Math.PI) / 180);
  return dx * dx + dy * dy <= radiusM * radiusM;
}

export function wellsNearby(pkg: RegionPackage, point: GeoPoint, radiusM: number): WellsNearby | null {
  const block: WellsBlock | undefined = pkg.payload.wells;
  if (!block) return null;
  const types = block.codeTables.wellTypes;
  const statuses = block.codeTables.statuses;
  const depths = block.codeTables.depthClasses;
  const byType: Record<string, number> = {};
  const boreDepth = { lt100: 0, '100-200': 0, '200-400': 0, gt400: 0, unbinned: 0 };
  let dugResolved = 0;
  let dugDry = 0;
  let total = 0;
  for (const row of block.points) {
    if (!within(radiusM, point.lat, point.lon, { lat: row[0], lon: row[1] })) continue;
    const type = types[row[2]] ?? 'other';
    const status = statuses[row[3]] ?? 'blank';
    total += 1;
    byType[type] = (byType[type] ?? 0) + 1;
    if (type === 'dug' && (status === 'dry' || status === 'operating')) {
      dugResolved += 1;
      if (status === 'dry') dugDry += 1;
    }
    if (type === 'bore') {
      const depth = row[4] >= 0 ? (depths[row[4]] ?? '') : '';
      if (depth === 'lt100' || depth === '100-200' || depth === '200-400' || depth === 'gt400') {
        boreDepth[depth] += 1;
      } else {
        boreDepth.unbinned += 1;
      }
    }
  }
  return {
    radiusM,
    dugResolved,
    dugDry,
    // نفس قاعدة البطاقة: floor(100 * D / N + 0.5).
    dryRate: dugResolved > 0 ? Math.floor((100 * dugDry) / dugResolved + 0.5) : null,
    byType,
    boreDepth,
    total,
  };
}
