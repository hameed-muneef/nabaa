/** حزمة صغيرة صالحة للاختبارات فقط. ليست جزءًا من التطبيق. */

import { checksumOf } from './package-loader';
import type { LayerMeta, PackageFile, PackagePayload } from './package-format';

const WIDTH = 10;
const HEIGHT = 10;
const CELL = 0.001;
const WEST = 44.0;
const NORTH = 15.1;

export function gridValues(fn: (row: number, col: number) => number): number[] {
  const out: number[] = [];
  for (let row = 0; row < HEIGHT; row += 1) {
    for (let col = 0; col < WIDTH; col += 1) out.push(fn(row, col));
  }
  return out;
}

function layer(
  key: string,
  labelAr: string,
  kind: LayerMeta['kind'],
  values: number[],
  extra: Partial<LayerMeta> = {},
): LayerMeta {
  return {
    key,
    labelAr,
    kind,
    source: 'مصدر تجريبي',
    sourceDate: '2026-01-01',
    // الدقة الأصلية للطبقة التجريبية = خلية الحزمة، لأنها تُحسب عليها.
    nativeResolutionDeg: CELL,
    values,
    ...extra,
  };
}

export function makePayload(overrides: Partial<PackagePayload> = {}): PackagePayload {
  const potential = gridValues((row, col) => row * 10 + col);
  const mask = gridValues((row, col) => (row === 9 && col === 9 ? 2 : 0));
  return {
    schemaVersion: 1,
    packageVersion: '1.0.0',
    regionId: 'test-region',
    regionNameAr: 'منطقة اختبار',
    system: 'volcanic-highlands',
    bbox: { west: WEST, south: NORTH - HEIGHT * CELL, east: WEST + WIDTH * CELL, north: NORTH },
    grid: { width: WIDTH, height: HEIGHT, cellSizeDeg: CELL },
    layers: [
      layer('potential', 'الأولوية', 'potential', potential),
      layer(
        'geology',
        'الخريطة الجيولوجية',
        'factor',
        gridValues(() => 60),
      ),
      layer('fault-density', 'كثافة الفوالق', 'factor', potential),
      layer(
        'wadi',
        'القرب من الوادي',
        'factor',
        gridValues((row, col) => 99 - (row * 10 + col)),
      ),
      layer('subsidence', 'الهبوط الأرضي', 'mask', mask, {
        gaps: 'لا قياسات بعد 2011',
      }),
    ],
    weights: [
      { key: 'fault-density', weight: 0.5 },
      { key: 'wadi', weight: 0.3 },
      { key: 'geology', weight: 0.2 },
    ],
    wellBaseline: { count: 0, source: 'لا يوجد' },
    calibration: { calibrated: false, sampleSize: 0 },
    subsidence: {
      sourceAr: 'قياسات InSAR تجريبية',
      periodAr: '2003-2011',
      maxRateCmPerYear: 30,
      severeThresholdCmPerYear: 14,
    },
    permitNotice: {
      textAr: 'الحفر حتى 80 م قد لا يحتاج ترخيصًا، وما فوق ذلك يحتاج إذنًا من فرع الهيئة.',
      maxUnlicensedDepthM: 60,
      oneTimeDeepeningM: 20,
    },
    sample: true,
    builtAt: '2026-12-25T00:00:00.000Z',
    ...overrides,
  };
}

export function makePackageFile(overrides: Partial<PackagePayload> = {}): PackageFile {
  const payload = makePayload(overrides);
  return { payload, checksum: checksumOf(payload) };
}

/** نقطة داخل الخلية (9,8): أفضل خلية غير محجوبة. */
export const POINT_NEAR_BEST = { lat: NORTH - 9.5 * CELL, lon: WEST + 8.5 * CELL };
/** نقطة داخل الخلية (9,9) المحجوبة بهبوط شديد. */
export const POINT_IN_SEVERE_MASK = { lat: NORTH - 9.5 * CELL, lon: WEST + 9.5 * CELL };
export const POINT_CENTER = { lat: NORTH - 5.5 * CELL, lon: WEST + 4.5 * CELL };
