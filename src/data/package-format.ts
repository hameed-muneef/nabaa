/**
 * صيغة حزمة المنطقة: تعريف واحد يستخدمه المحمّل والمحرك والمولّد.
 * الشكل الكامل موثّق في docs/REGION_PACKAGE_FORMAT.md.
 */

export const PACKAGE_SCHEMA_VERSION = 1;

export type SystemId = 'volcanic-highlands' | 'tihama' | 'eastern-plateau' | 'closed-basins';

export const SYSTEM_LABELS: Record<SystemId, string> = {
  'volcanic-highlands': 'المرتفعات البركانية',
  tihama: 'السهل الساحلي (تهامة)',
  'eastern-plateau': 'الهضبة الشرقية وأودية الأطراف الصحراوية',
  'closed-basins': 'الأحواض المغلقة داخل المرتفعات',
};

export type LayerKind = 'potential' | 'factor' | 'mask';

/** أساس الطبقة: مقيسة، أو مرسومة من خريطة، أو مشتقة، أو مؤشر غير مباشر (proxy). */
export type LayerBasis = 'measured' | 'mapped' | 'derived' | 'proxy';

export interface ValidationSummary {
  readonly label: string;
  readonly ranAt: string;
  readonly pairs: number;
  readonly concordance: number;
  readonly ci95: readonly [number, number];
  readonly conclusive: boolean;
  readonly minPairsForClaim: number;
  readonly measuredAgainstChecksum: string;
}

export interface LayerMeta {
  /** معرّف ثابت: potential, geology, fault-density, ... */
  readonly key: string;
  readonly labelAr: string;
  readonly kind: LayerKind;
  /** المصدر كما يظهر للمستخدم، مثال: «YGSMRB 1:100000». */
  readonly source: string;
  /** تاريخ المصدر، ISO date. */
  readonly sourceDate: string;
  /** الفجوة المعروفة في هذه الطبقة، إن وُجدت. */
  readonly gaps?: string;
  /**
   * الدقة التي حُسبت عليها الطبقة فعلًا، بالدرجات. ليست خلية الحزمة:
   * سطح مُعاد معاينته من 0.005° يُعلن 0.005 حتى لو جلس على شبكة أدق.
   */
  readonly nativeResolutionDeg: number;
  /** أساس الطبقة: مقيسة أو مرسومة أو مشتقة أو مؤشر غير مباشر. */
  readonly basis?: LayerBasis;
  /**
   * لطبقة صنف الصخر: «مجموعة ليثولوجية» لا تكوين. GLiM لا يحلّ إلى تكوينات،
   * فالحقل يمنع أن تصف الشاشة ما لا تقوله الطبقة.
   */
  readonly classKind?: 'lithological-group';
  /** قيم الصفوف بالتتابع: row-major، الطول = width * height. */
  readonly values: readonly number[];
}

export interface BoundingBox {
  readonly west: number;
  readonly south: number;
  readonly east: number;
  readonly north: number;
}

export interface GridSpec {
  readonly width: number;
  readonly height: number;
  readonly cellSizeDeg: number;
}

export interface WellBaseline {
  /** عدد الآبار المعروفة النتيجة داخل هذه المنطقة. صفر يعني: لا معايرة ممكنة. */
  readonly count: number;
  readonly source: string;
  readonly note?: string;
}

export interface Calibration {
  readonly calibrated: boolean;
  readonly method?: string;
  readonly sampleSize: number;
}

export interface SubsidenceMeta {
  readonly sourceAr: string;
  readonly periodAr: string;
  readonly maxRateCmPerYear: number;
  readonly severeThresholdCmPerYear: number;
}

export interface PermitNotice {
  readonly textAr: string;
  readonly maxUnlicensedDepthM: number;
  readonly oneTimeDeepeningM: number;
}

export interface WeightEntry {
  readonly key: string;
  readonly weight: number;
}

/**
 * طبقة الآبار المرجعية: أقرب بئر معروف ومنسوبه، للعرض فقط.
 * ليست معايرة: كل سجل فيها بئر أنتج ماءً، ولا بئر جاف واحد فيها.
 */
export interface ReferenceWell {
  readonly wellId: string;
  readonly district: string;
  readonly lat: number;
  readonly lon: number;
  readonly waterLevelM: number | null;
  readonly ecUScm: number | null;
}

export interface WellsReference {
  readonly count: number;
  readonly withWaterLevel: number;
  readonly recordsOutsideWindow: number;
  readonly source: string;
  readonly sourceDate: string;
  readonly coordinateType: string;
  readonly wellStatus: string;
  readonly gaps: string;
  /** true في كل حزمة: الحقل موجود كي لا يقرأه كود لاحق كأنه معايرة. */
  readonly notCalibration: true;
  readonly points: readonly ReferenceWell[];
}

/** سياق من مسح قديم: ليس سجلات آبار مقدَّمة، ولا يدخل أي حساب مكاني بلا إحداثيين. */
export interface CalibrationContext {
  readonly source: string;
  readonly sourceUrl: string;
  readonly surveyYears: string;
  readonly records: number;
  readonly placeable: boolean;
  readonly coordinateType: string;
  readonly notWellRecords: true;
  readonly rule: string;
  readonly gaps: string;
  readonly withCoordinates?: number;
  readonly recordsFromTable5?: number;
  readonly recordsFromNarrative?: number;
  readonly ambiguousHeld?: number;
  readonly byOutcome?: {
    readonly success: number;
    readonly dry: number;
    /** جفت موسميًا: حالة مستقلة عن الجاف المطلق. */
    readonly seasonalDry?: number;
    readonly abandoned: number;
    readonly unknown: number;
  };
  readonly recordsData: readonly {
    readonly wellRef: string;
    readonly localityText: string | null;
    readonly lat: number | null;
    readonly lon: number | null;
    readonly drilledYear: number | null;
    readonly drilledYearRaw?: string | null;
    readonly totalDepthM: number | null;
    readonly staticLevelM: number | null;
    readonly yieldLps: number | null;
    readonly specificConductanceUScm: number | null;
    readonly outcome: string | null;
    readonly statusRaw?: string | null;
    readonly statusAmbiguous?: boolean;
    readonly rockType: string | null;
    readonly note: string | null;
    readonly qualifiers?: readonly string[];
    readonly page?: string | null;
    readonly recordType?: string | null;
    readonly parseFlag?: string | null;
  }[];
}

export type WellStatus = 'dry' | 'operating' | 'abandoned' | 'intermittent' | 'blank';
export type WellType = 'dug' | 'bore' | 'dug_bore' | 'monitoring' | 'other';

/**
 * نقطة بئر: مصفوفة أرقام بترتيب `pointFields`، لا كائنًا بأسماء.
 * 14,100 نقطة ككائنات تعني مئات الكيلوبايت من أسماء الحقول المكرّرة.
 */
export type WellPoint = readonly [number, number, number, number, number, number];

/** جداول رموز الكتلة: النوع والحالة والعمق ومصدر الحالة. */
export interface WellCodeTables {
  readonly wellTypes: readonly string[];
  readonly statuses: readonly string[];
  readonly depthClasses: readonly string[];
  readonly statusSources: readonly string[];
}

/** عدّ نوع واحد: حالاته الخمس وتبويبات عمقه. */
export interface WellTypeBlock {
  readonly count: number;
  readonly statusCounts: Readonly<Record<string, number>>;
  readonly depthBins: Readonly<Record<string, number>>;
  readonly depthUnbinned: number;
}

/** كتلة الآبار ذات النتيجة: ما يُبنى منه معدل الجفاف وحكاية العمق. */
export interface WellsBlock {
  readonly count: number;
  readonly resolvedCount: number;
  readonly resolvedStatuses: readonly WellStatus[];
  readonly wellTypes: readonly string[];
  readonly typeCounts: Readonly<Record<string, number>>;
  /** حالات المحفور وحده: هي مقام المعدل. */
  readonly statusCounts: Readonly<Record<string, number>>;
  readonly byType: Readonly<Record<string, WellTypeBlock>>;
  readonly depthBins: readonly string[];
  readonly pointFields: readonly string[];
  readonly codeTables: WellCodeTables;
  readonly source: string;
  readonly sourceDate: string;
  readonly depthSource?: string;
  readonly bbox: BoundingBox;
  readonly rowsInSourceFile: number;
  readonly selection?: Readonly<Record<string, number>>;
  readonly gaps: string;
  readonly points: readonly WellPoint[];
}

export type ScoreInstrument = 'refit_logistic' | 'hand_weighted_index';
export type ScoreKind = 'six-factor-refit' | 'fewer-inputs' | 'terrain-derived';

/** سطح الدرجة: أي أداة قاسته، بأي مدخلات، وعلى أي دقة، وبأي وحدة. */
export interface ScoreBlock {
  readonly instrument: ScoreInstrument;
  readonly provenance: {
    readonly kind: ScoreKind;
    readonly factors: readonly string[];
    readonly weights: Readonly<Record<string, number>>;
    readonly intercept: number;
    readonly standardisation: {
      readonly order: readonly string[];
      readonly mean: Readonly<Record<string, number>>;
      readonly sd: Readonly<Record<string, number>>;
      readonly units: Readonly<Record<string, string>>;
      readonly note?: string;
      readonly formula?: string;
    };
    readonly note: string;
  };
  readonly values: {
    readonly unit: 'rank-index-0-100';
    readonly higherIsBetter: boolean;
    readonly notProbability: boolean;
  };
  readonly coverage: {
    readonly cells: number;
    readonly missingCells: number;
    readonly missingShare: number;
    readonly nativeResolutionDeg: number;
    readonly sourceGrid?: readonly number[];
    readonly resampling: string;
    readonly crs: string;
  };
  readonly rankCuts: readonly [number, number];
  readonly caveat: string;
  readonly source: string;
  readonly sourceDate: string;
}

/** صنف صخري واحد: رمزه في الطبقة، اسمه بالعربية والإنجليزية. */
export interface RockClassEntry {
  readonly class: string;
  readonly nameAr: string;
  readonly nameEn?: string;
}

export interface PackagePayload {
  readonly schemaVersion: number;
  readonly packageVersion: string;
  readonly regionId: string;
  readonly regionNameAr: string;
  readonly system: SystemId;
  readonly bbox: BoundingBox;
  /** نطاق العمل المعلن لهذه الحزمة. غيابه يعني أن حدود الحزمة هي نطاقها. */
  readonly coverage?: BoundingBox;
  readonly grid: GridSpec;
  readonly layers: readonly LayerMeta[];
  readonly weights: readonly WeightEntry[];
  readonly wellBaseline: WellBaseline;
  /** تربيط رموز طبقة rock-class بأسمائها: التطبيق لا يثبّت الأسماء في شيفرته. */
  readonly rockClasses?: Readonly<Record<string, RockClassEntry>>;
  /** كتلة الآبار ذات النتيجة: معدل الجفاف يُبنى منها. */
  readonly wells?: WellsBlock;
  /** سطح الدرجة من النموذج. مطلوب متى حملت الحزمة نتيجة آبار. */
  readonly score?: ScoreBlock;
  /** طبقة مرجعية للعرض فقط؛ لا تدخل في الدرجة ولا في المعايرة. */
  readonly wellsReference?: WellsReference;
  readonly calibration: Calibration;
  /** سياق مسح USGS القديم؛ للعرض والتفسير فقط. */
  readonly calibrationContext?: CalibrationContext;
  readonly validation?: ValidationSummary;
  readonly subsidence: SubsidenceMeta;
  readonly permitNotice: PermitNotice;
  /** true تعني أن هذا ملف تجريبي للاختبار، ويجب ألا يُعرض كبيانات حقيقية. */
  readonly sample: boolean;
  readonly builtAt: string;
}

export interface RegionPackage {
  readonly payload: PackagePayload;
  readonly checksum: string;
}

export interface GeoPoint {
  readonly lat: number;
  readonly lon: number;
}

/** الحزمة كما تُخزَّن على القرص: الحمولة والتجزئة. */
export interface PackageFile {
  readonly payload: PackagePayload;
  readonly checksum: string;
}

/** أمتار الخلية من دقة معلنة بالدرجات، على خط عرض معيّن. */
export function metersPerDegree(nativeResolutionDeg: number, lat: number): number {
  return nativeResolutionDeg * 111_320 * Math.cos((lat * Math.PI) / 180);
}

export function findLayer(pkg: RegionPackage, key: string): LayerMeta | undefined {
  return pkg.payload.layers.find((layer) => layer.key === key);
}

export function packageCovers(pkg: RegionPackage, point: GeoPoint): boolean {
  const { bbox } = pkg.payload;
  return (
    point.lat >= bbox.south &&
    point.lat <= bbox.north &&
    point.lon >= bbox.west &&
    point.lon <= bbox.east
  );
}

export interface CellRef {
  readonly row: number;
  readonly col: number;
}

export function cellOf(pkg: RegionPackage, point: GeoPoint): CellRef | null {
  if (!packageCovers(pkg, point)) return null;
  const { bbox, grid } = pkg.payload;
  const col = Math.floor((point.lon - bbox.west) / grid.cellSizeDeg);
  const row = Math.floor((bbox.north - point.lat) / grid.cellSizeDeg);
  if (row < 0 || col < 0 || row >= grid.height || col >= grid.width) return null;
  return { row, col };
}

export function cellCenter(pkg: RegionPackage, cell: CellRef): GeoPoint {
  const { bbox, grid } = pkg.payload;
  return {
    lat: bbox.north - (cell.row + 0.5) * grid.cellSizeDeg,
    lon: bbox.west + (cell.col + 0.5) * grid.cellSizeDeg,
  };
}

export function valueAt(layer: LayerMeta, grid: GridSpec, cell: CellRef): number {
  if (cell.row < 0 || cell.col < 0 || cell.row >= grid.height || cell.col >= grid.width) return 0;
  return layer.values[cell.row * grid.width + cell.col] ?? 0;
}

const EARTH_RADIUS_M = 6_371_008.8;

export function distanceMeters(a: GeoPoint, b: GeoPoint): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLon = toRad(b.lon - a.lon);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** أبعاد الخلية بالأمتار عند خط عرض معيّن، للعرض وللبحث بنصف قطر. */
export function cellSizeMeters(grid: GridSpec, lat: number): { x: number; y: number } {
  const y = grid.cellSizeDeg * 111_320;
  const x = grid.cellSizeDeg * 111_320 * Math.cos((lat * Math.PI) / 180);
  return { x, y };
}
