/**
 * نطاق التغطية وقواعد الثقة المكانية، كما حددها صاحب المشروع في مواصفات المرحلة الأولى.
 *
 * نطاق العمل المعلن: 15°39'–16°00' شمالًا (15.65–16.00) و43°45'–44°06' شرقًا
 * (43.75–44.10). خارجه لا تُحسب درجة ويُعرض «لا توجد تغطية». وهذا أضيق من نطاق
 * الحزمة المنزّلة (15.65–16.15 شمالًا و43.70–44.10 شرقًا)، فالنطاقان يُطبَّقان معًا:
 * لا نتيجة خارج أيّهما. رُفع الحد الشمالي إلى 16.00 بقرار صاحب المشروع كي تدخل آباره
 * الستة (15.923–15.930) وخمير (15.9879) داخل النطاق المعلن.
 */

import { distanceMeters, packageCovers, type GeoPoint, type RegionPackage } from '../data/package-format';

/** نطاق العمل المعلن في المواصفات. */
export const COVERAGE = {
  west: 43.75,
  south: 15.65,
  east: 44.1,
  north: 16.0,
} as const;

/**
 * ريدة (مديرية ريدة، عمران) كما تعطيها خريطة الشارع المفتوح عبر Nominatim.
 * الإحداثيات مصدرها مُسجَّل هنا كي تُراجع، لا تُخفى في زاوية.
 */
export const RAIDA = { lat: 15.814206, lon: 44.040852 } as const;

/**
 * شرق ريدة وشمال شرقها: ثغرة بيانات، لا خلاف بين دراستين.
 *
 * حفر USGS الخمسة الجافة كانت في البازلت 4 كم شمال شرق ريدة، وUSGS نفسه يصف نتيجتها
 * بأنها غير حاسمة. و«أفضل خزان شرق ريدة» عند العبيدي يعني الغرابن الغريني شرق البلدة،
 * وهي أرض مختلفة. فالنص يقول «بيانات غير كافية»، لا «الدراسات تتعارض».
 *
 * النطاق: الشمال الشرقي (22.5°) إلى الشرق (112.5°)، داخل 60 كم.
 */
export const RAIDA_DATA_GAP = {
  fromBearing: 22.5,
  toBearing: 112.5,
  maxDistanceM: 60_000,
} as const;

/** اسم قديم محفوظ للتوافق في الاختبارات. */
export const RAIDA_DISAGREEMENT = RAIDA_DATA_GAP;

export type CoverageStatus = 'inside' | 'outside-declared' | 'outside-package';

/**
 * نطاق الحزمة قد يكون أوسع من نطاق العمل المعلن. الحزمة تعلن نطاقها في `coverage`،
 * وإن لم تُعلنه فحدودها هي نطاقها. والفرق بين الحالتين يظهر في نص الرفض، لا يُخفى.
 */
export function effectiveCoverage(pkg: RegionPackage) {
  return pkg.payload.coverage ?? pkg.payload.bbox;
}

export function coverageStatus(pkg: RegionPackage, point: GeoPoint): CoverageStatus {
  const declared = effectiveCoverage(pkg);
  const insideDeclared =
    point.lat >= declared.south &&
    point.lat <= declared.north &&
    point.lon >= declared.west &&
    point.lon <= declared.east;
  if (insideDeclared) return 'inside';
  return packageCovers(pkg, point) ? 'outside-declared' : 'outside-package';
}

export function insideCoverage(point: GeoPoint): boolean {
  return (
    point.lat >= COVERAGE.south &&
    point.lat <= COVERAGE.north &&
    point.lon >= COVERAGE.west &&
    point.lon <= COVERAGE.east
  );
}

/** اتجاه من نقطة إلى نقطة، بالدرجات من الشمال، مع عقارب الساعة. */
export function bearingDegrees(from: GeoPoint, to: GeoPoint): number {
  const toRad = (value: number) => (value * Math.PI) / 180;
  const dLon = toRad(to.lon - from.lon);
  const lat1 = toRad(from.lat);
  const lat2 = toRad(to.lat);
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  const degrees = (Math.atan2(y, x) * 180) / Math.PI;
  return (degrees + 360) % 360;
}

/**
 * هل النقطة شرق ريدة أو شمال شرقها، داخل المدى الذي تتعارض فيه الدراسات؟
 * شرق = 90°، شمال شرق = 45°، فنطاق 45°–135° يغطيهما مع الجنوب الشرقي.
 */
export function inRaidaDataGap(point: GeoPoint): boolean {
  const distance = distanceMeters(RAIDA, point);
  if (distance > RAIDA_DATA_GAP.maxDistanceM) return false;
  const bearing = bearingDegrees(RAIDA, point);
  return bearing >= RAIDA_DATA_GAP.fromBearing && bearing <= RAIDA_DATA_GAP.toBearing;
}

/** اسم قديم: نفس الدالة. */
export const inRaidaDisagreementZone = inRaidaDataGap;
