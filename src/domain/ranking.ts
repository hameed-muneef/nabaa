/**
 * محرك الترتيب: دالة صرفة، بلا React وبلا شبكة وبلا حالة.
 * قواعد الصدق نفسها الموجودة في `confidence.ts` تُستدعى هنا لكل خلية، فلا يوجد مكان
 * ثانٍ يقرر هل تُعطى درجة أم لا.
 */

import { evaluateSite, type Confidence } from './confidence';
import { coverageStatus, inRaidaDataGap } from './coverage';
import { wellsConfidenceFor, type ApprovedWell, type WellsConfidence } from './approved-wells';
import {
  cellCenter,
  cellOf,
  distanceMeters,
  findLayer,
  packageCovers,
  valueAt,
  type CellRef,
  type GeoPoint,
  type RegionPackage,
} from '../data/package-format';

export type RefusalCode = 'outside' | 'no-drill' | 'no-baseline' | 'no-layer';

export interface Candidate {
  readonly lat: number;
  readonly lon: number;
  readonly score: number;
  readonly confidence: Confidence;
  readonly distanceM: number;
  readonly reasons: readonly string[];
  readonly gaps: readonly string[];
  readonly subsidence: 'none' | 'moderate';
}

export type Assessment =
  | {
      readonly kind: 'refused';
      readonly code: RefusalCode;
      readonly reason: string;
      readonly gaps: readonly string[];
      readonly sample: boolean;
    }
  | {
      readonly kind: 'ranked';
      readonly candidates: readonly Candidate[];
      readonly confidence: Confidence;
      readonly gaps: readonly string[];
      readonly sample: boolean;
      readonly excludedByMask: number;
      readonly searchedCells: number;
      readonly wellsConfidence: WellsConfidence;
      readonly wellsReason: string;
      readonly caveats: readonly string[];
    };

export interface AssessOptions {
  /** الآبار المعتمدة فقط. البلاغات في الانتظار لا تدخل هنا. */
  readonly approvedWells?: readonly ApprovedWell[];
  /** نصف قطر البحث بالمتر. */
  readonly radiusM?: number;
  /** أقصى عدد مواقع مقترحة. */
  readonly topN?: number;
  /** أقل مسافة بين موقعين مقترحين، كي لا تكون القائمة خمس نسخ من نفس المكان. */
  readonly minSeparationM?: number;
}

const DEFAULTS = { radiusM: 1500, topN: 5, minSeparationM: 600 } as const;

/** 2 = هبوط شديد، لا تحفر. 1 = هبوط متوسط، تحذير. */
const SEVERE_MASK = 2;
const MODERATE_MASK = 1;

/**
 * طبقات الحجب تُوجد بنوعها لا بمفتاحها، وقد تكون أكثر من واحدة (هبوط، انحدار).
 * الخلية تأخذ أشدّها: لا تُقيَّم خلية حجبها الشديد لأن طبقة أخرى أخفّ.
 */
function maskLayersOf(pkg: RegionPackage) {
  return pkg.payload.layers.filter((layer) => layer.kind === 'mask');
}

function maskOf(pkg: RegionPackage, cell: CellRef): number {
  let worst = 0;
  for (const mask of maskLayersOf(pkg)) {
    worst = Math.max(worst, valueAt(mask, pkg.payload.grid, cell));
  }
  return worst;
}

function baseGaps(pkg: RegionPackage): string[] {
  const gaps: string[] = [];
  if (pkg.payload.sample) {
    gaps.push('بيانات تجريبية مُولَّدة للاختبار، وليست بيانات حقيقية عن الموقع.');
  }
  if (!pkg.payload.calibration.calibrated) {
    gaps.push('أوزان النموذج غير معايرة على آبار معروفة النتيجة، فالثقة لا تتجاوز «منخفضة».');
    gaps.push('هذه نتيجة فرز إقليمي غير معاير، ويجب فحص VES ميداني قبل أي حفر.');
  }
  if (pkg.payload.wellBaseline.count === 0) {
    gaps.push('لا سجل آبار معروف النتيجة داخل هذه المنطقة.');
  }
  const reference = pkg.payload.wellsReference;
  if (reference && reference.count > 0) {
    gaps.push(
      `طبقة الآبار المرجعية (${reference.count} بئرًا) للعرض فقط: كلها آبار أنتجت ماءً، ولا بئر جاف فيها، فلا تُقرأ كمعايرة ولا ترفع الثقة.`,
    );
  }
  for (const layer of pkg.payload.layers) {
    if (layer.gaps) gaps.push(`${layer.labelAr}: ${layer.gaps}`);
  }
  return gaps;
}

function reasonsFor(pkg: RegionPackage, cell: CellRef, score: number): string[] {
  const reasons: string[] = [];
  const weights = [...pkg.payload.weights].sort((a, b) => b.weight - a.weight);
  for (const entry of weights) {
    const layer = findLayer(pkg, entry.key);
    if (!layer || layer.kind !== 'factor') continue;
    const value = valueAt(layer, pkg.payload.grid, cell);
    if (value < 55) continue;
    reasons.push(`${layer.labelAr}: ${Math.round(value)} من 100 (وزن ${entry.weight.toFixed(2)})`);
    if (reasons.length === 2) break;
  }
  if (reasons.length === 0) {
    reasons.push(
      `درجة الأولوية في هذه الخلية ${Math.round(score)} من 100، ولا عامل واحد يفسرها وحده.`,
    );
  }
  return reasons;
}

export function assess(
  point: GeoPoint,
  pkg: RegionPackage,
  options: AssessOptions = {},
): Assessment {
  const radiusM = options.radiusM ?? DEFAULTS.radiusM;
  const topN = options.topN ?? DEFAULTS.topN;
  const minSeparationM = options.minSeparationM ?? DEFAULTS.minSeparationM;
  const gaps = baseGaps(pkg);
  const sample = pkg.payload.sample;

  // نطاق العمل المعلن لهذه الحزمة. خارجه لا درجة، والنص يقول أيّ نطاق رفض النقطة.
  const coverage = coverageStatus(pkg, point);
  if (coverage !== 'inside') {
    const declared = pkg.payload.coverage ?? pkg.payload.bbox;
    return {
      kind: 'refused',
      code: 'outside',
      reason:
        coverage === 'outside-declared'
          ? `لا توجد تغطية: النقطة خارج نطاق العمل المعلن (${declared.south}–${declared.north} شمالًا، ${declared.west}–${declared.east} شرقًا)، مع أن الحزمة تحمل بيانات أوسع. النطاق قرار صاحب المشروع، فلا نحسب خارجه.`
          : 'لا توجد تغطية: النقطة خارج حدود الحزمة المنزّلة.',
      gaps,
      sample,
    };
  }

  if (!packageCovers(pkg, point)) {
    return {
      kind: 'refused',
      code: 'outside',
      reason: 'الموقع المختار خارج نطاق الحزمة المنزّلة، فلا توجد بيانات له.',
      gaps,
      sample,
    };
  }

  const potential = findLayer(pkg, 'potential');
  const geology = findLayer(pkg, 'geology');
  const masks = maskLayersOf(pkg);
  const mask = masks[0];

  if (!potential || !geology || masks.length === 0) {
    return {
      kind: 'refused',
      code: 'no-layer',
      reason: !geology
        ? 'الخريطة الجيولوجية الرقمية غير متاحة لهذه المنطقة، فلا تُحسب درجة.'
        : !mask
          ? 'طبقة «لا تحفر هنا» غير متاحة، ولا يمكن إعطاء توصية بلا فحص الهبوط.'
          : 'شبكة الأولوية غير مشحونة لهذه المنطقة بعد.',
      gaps,
      sample,
    };
  }

  const layers = {
    geology: 'available' as const,
    wells: pkg.payload.wellBaseline.count > 0 ? ('available' as const) : ('missing' as const),
    grid: 'available' as const,
  };

  const packageLevel = evaluateSite({
    layers,
    calibrated: pkg.payload.calibration.calibrated,
    rawScore: 0,
  });
  if (packageLevel.kind === 'refused') {
    return { kind: 'refused', code: 'no-baseline', reason: packageLevel.reason, gaps, sample };
  }

  const selected = cellOf(pkg, point);
  if (selected && maskOf(pkg, selected) >= SEVERE_MASK) {
    return {
      kind: 'refused',
      code: 'no-drill',
      reason: `هذه النقطة داخل نطاق هبوط شديد (${pkg.payload.subsidence.periodAr})، ولا نرشّح الحفر فيها. ${pkg.payload.subsidence.sourceAr}`,
      gaps,
      sample,
    };
  }

  const { grid, bbox } = pkg.payload;
  const dLat = radiusM / 111_320;
  const dLon = dLat / Math.max(0.2, Math.cos((point.lat * Math.PI) / 180));

  const rowFrom = Math.max(0, Math.floor((bbox.north - (point.lat + dLat)) / grid.cellSizeDeg));
  const rowTo = Math.min(
    grid.height - 1,
    Math.ceil((bbox.north - (point.lat - dLat)) / grid.cellSizeDeg),
  );
  const colFrom = Math.max(0, Math.floor((point.lon - dLon - bbox.west) / grid.cellSizeDeg));
  const colTo = Math.min(
    grid.width - 1,
    Math.ceil((point.lon + dLon - bbox.west) / grid.cellSizeDeg),
  );

  let searchedCells = 0;
  let excludedByMask = 0;
  const scored: Candidate[] = [];

  for (let row = rowFrom; row <= rowTo; row += 1) {
    for (let col = colFrom; col <= colTo; col += 1) {
      const cell: CellRef = { row, col };
      const center = cellCenter(pkg, cell);
      const distanceM = distanceMeters(point, center);
      if (distanceM > radiusM) continue;
      searchedCells += 1;

      const cellMask = maskOf(pkg, cell);
      // قاعدة صلبة: خلية الهبوط الشديد لا تُقيَّم أبدًا، ولو كانت أعلى خلية في الشبكة.
      if (cellMask >= SEVERE_MASK) {
        excludedByMask += 1;
        continue;
      }

      const score = valueAt(potential, grid, cell);
      const evaluation = evaluateSite({
        layers,
        calibrated: pkg.payload.calibration.calibrated,
        rawScore: score,
      });
      if (evaluation.kind !== 'scored') continue;

      const cellGaps = [...gaps];
      if (cellMask === MODERATE_MASK) {
        cellGaps.push('هبوط أرضي متوسط مسجّل في هذه الخلية: تحقّق قبل الحفر.');
      }

      if (inRaidaDataGap(center)) {
        // شرق ريدة وشمال شرقها: ثغرة بيانات، لا خلاف بين دراستين.
        cellGaps.push(
          'شرق ريدة وشمال شرقها: بيانات غير كافية. حفر USGS الجافة هناك كانت في البازلت ونتيجتها غير حاسمة، فلا نستنتج منها شيئًا.',
        );
      }

      scored.push({
        lat: center.lat,
        lon: center.lon,
        score: evaluation.score,
        confidence: evaluation.confidence,
        distanceM,
        reasons: reasonsFor(pkg, cell, evaluation.score),
        gaps: cellGaps,
        subsidence: cellMask === MODERATE_MASK ? 'moderate' : 'none',
      });
    }
  }

  scored.sort((a, b) => b.score - a.score || a.distanceM - b.distanceM);

  const candidates: Candidate[] = [];
  for (const candidate of scored) {
    if (candidates.length >= topN) break;
    const tooClose = candidates.some(
      (chosen) => distanceMeters(chosen, candidate) < minSeparationM,
    );
    if (tooClose) continue;
    candidates.push(candidate);
  }

  const confidence: Confidence = candidates[0]?.confidence ?? 'low';
  const wells = wellsConfidenceFor(point, options.approvedWells ?? []);
  const caveats: string[] = [];
  if (wells.level === 'none') {
    caveats.push('لا بئر معتمد قريب، فلا شيء يعاير هذا الموضع.');
  }
  if (inRaidaDataGap(point)) {
    caveats.push('شرق ريدة وشمال شرقها: بيانات غير كافية، والثقة منخفضة.');
  }

  return {
    kind: 'ranked',
    candidates,
    confidence,
    gaps,
    sample,
    excludedByMask,
    searchedCells,
    wellsConfidence: wells.level,
    wellsReason: wells.reason,
    caveats,
  };
}
