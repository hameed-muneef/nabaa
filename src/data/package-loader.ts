/**
 * محمّل الحزمة: يتحقق من الشكل ومن التجزئة، ويرفض أي حزمة لا تصلح.
 * الرفض صريح برسائل عربية، لأن المستخدم يجب أن يعرف لماذا لم تعمل الحزمة.
 */

import { sha256Hex } from './sha256';
import {
  PACKAGE_SCHEMA_VERSION,
  type LayerBasis,
  type LayerMeta,
  type PackagePayload,
  type RegionPackage,
  type SystemId,
} from './package-format';

export type LoadResult =
  | { readonly ok: true; readonly pkg: RegionPackage }
  | { readonly ok: false; readonly errors: readonly string[] };

const SYSTEMS: readonly SystemId[] = [
  'volcanic-highlands',
  'tihama',
  'eastern-plateau',
  'closed-basins',
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function numbers(value: unknown): number[] | null {
  if (!Array.isArray(value)) return null;
  const out: number[] = [];
  for (const item of value) {
    if (typeof item !== 'number' || !Number.isFinite(item)) return null;
    out.push(item);
  }
  return out;
}

/** التجزئة تُحسب على نفس التسلسل الذي كُتبت به الحمولة، فلا ترتيب مفاتيح آخر. */
export function checksumOf(payload: PackagePayload): string {
  return sha256Hex(JSON.stringify(payload));
}

function validateLayers(
  raw: unknown,
  width: number,
  height: number,
  cellSizeDeg: number,
  errors: string[],
): LayerMeta[] {
  if (!Array.isArray(raw)) {
    errors.push('الحزمة لا تحتوي قائمة طبقات.');
    return [];
  }
  const layers: LayerMeta[] = [];
  for (const [index, entry] of raw.entries()) {
    if (!isRecord(entry)) {
      errors.push(`الطبقة رقم ${index + 1} ليست كائنًا صالحًا.`);
      continue;
    }
    const key = entry.key;
    const labelAr = entry.labelAr;
    const kind = entry.kind;
    const source = entry.source;
    const sourceDate = entry.sourceDate;
    const values = numbers(entry.values);
    if (typeof key !== 'string' || key === '') {
      errors.push(`الطبقة رقم ${index + 1} بلا معرّف.`);
      continue;
    }
    if (typeof labelAr !== 'string' || labelAr === '') {
      errors.push(`الطبقة «${key}» بلا اسم عربي.`);
    }
    if (kind !== 'potential' && kind !== 'factor' && kind !== 'mask') {
      errors.push(`الطبقة «${key}» بنوع غير معروف.`);
    }
    if (typeof source !== 'string' || source === '') {
      errors.push(`الطبقة «${key}» بلا مصدر.`);
    }
    if (typeof sourceDate !== 'string' || sourceDate === '') {
      errors.push(`الطبقة «${key}» بلا تاريخ مصدر.`);
    }
    if (!values) {
      errors.push(`قيم الطبقة «${key}» غير صالحة.`);
      continue;
    }
    if (values.length !== width * height) {
      errors.push(`الطبقة «${key}» فيها ${values.length} خلية والمتوقع ${width * height}.`);
      continue;
    }
    const native = entry.nativeResolutionDeg;
    if (typeof native !== 'number' || native <= 0) {
      errors.push(
        `الطبقة «${key}» بلا دقة أصلية معلنة: الدقة لا تُستنتج من شبكة الحزمة، ` +
          'فطبقة مُعاد معاينتها كانت ستعلن دقة الشبكة.',
      );
    } else if (cellSizeDeg > 0 && native < cellSizeDeg * (1 - 1e-9)) {
      errors.push(`الطبقة «${key}» تدّعي دقة أدق من شبكة الحزمة (${native}° على ${cellSizeDeg}°).`);
    }
    layers.push({
      key,
      labelAr: typeof labelAr === 'string' ? labelAr : key,
      kind: kind === 'potential' || kind === 'factor' || kind === 'mask' ? kind : 'factor',
      source: typeof source === 'string' ? source : '',
      sourceDate: typeof sourceDate === 'string' ? sourceDate : '',
      ...(typeof entry.gaps === 'string' ? { gaps: entry.gaps } : {}),
      ...(typeof entry.basis === 'string' ? { basis: entry.basis as LayerBasis } : {}),
      ...(entry.classKind === 'lithological-group' ? { classKind: 'lithological-group' as const } : {}),
      nativeResolutionDeg: typeof native === 'number' ? native : 0,
      values,
    });
  }
  return layers;
}

export function parsePackage(raw: unknown): LoadResult {
  const errors: string[] = [];

  if (!isRecord(raw)) return { ok: false, errors: ['الملف ليس حزمة صالحة.'] };
  const checksum = raw.checksum;
  const payloadRaw = raw.payload;
  if (typeof checksum !== 'string' || checksum.length !== 64) {
    errors.push('الحزمة بلا تجزئة صالحة.');
  }
  if (!isRecord(payloadRaw)) return { ok: false, errors: [...errors, 'الحزمة بلا حمولة.'] };

  const p = payloadRaw;
  if (p.schemaVersion !== PACKAGE_SCHEMA_VERSION) {
    errors.push(`إصدار صيغة الحزمة غير مدعوم: ${String(p.schemaVersion)}.`);
  }
  if (typeof p.packageVersion !== 'string' || p.packageVersion === '') {
    errors.push('الحزمة بلا رقم إصدار.');
  }
  if (typeof p.regionId !== 'string' || p.regionId === '') {
    errors.push('الحزمة بلا معرّف منطقة.');
  }
  if (typeof p.regionNameAr !== 'string' || p.regionNameAr === '') {
    errors.push('الحزمة بلا اسم منطقة عربي.');
  }
  if (typeof p.system !== 'string' || !SYSTEMS.includes(p.system as SystemId)) {
    errors.push('نظام الحزمة الهيدروجيولوجي غير معروف.');
  }

  const bbox = isRecord(p.bbox) ? p.bbox : null;
  if (
    !bbox ||
    typeof bbox.west !== 'number' ||
    typeof bbox.south !== 'number' ||
    typeof bbox.east !== 'number' ||
    typeof bbox.north !== 'number' ||
    bbox.west >= bbox.east ||
    bbox.south >= bbox.north
  ) {
    errors.push('حدود الحزمة غير صالحة.');
  }

  const grid = isRecord(p.grid) ? p.grid : null;
  const width = grid && typeof grid.width === 'number' ? grid.width : 0;
  const height = grid && typeof grid.height === 'number' ? grid.height : 0;
  const cellSizeDeg = grid && typeof grid.cellSizeDeg === 'number' ? grid.cellSizeDeg : 0;
  if (!grid || width <= 0 || height <= 0 || cellSizeDeg <= 0) {
    errors.push('شبكة الحزمة غير صالحة.');
  }

  const layers =
    width > 0 && height > 0 ? validateLayers(p.layers, width, height, cellSizeDeg, errors) : [];
  if (layers.length > 0) {
    if (!layers.some((layer) => layer.kind === 'potential')) {
      errors.push('الحزمة بلا طبقة أولوية (potential).');
    }
    if (!layers.some((layer) => layer.kind === 'mask')) {
      errors.push('الحزمة بلا طبقة حجب (mask)، ولا يمكن الحكم بلا طبقة «لا تحفر هنا».');
    }
  }

  const wellBaseline = isRecord(p.wellBaseline) ? p.wellBaseline : null;
  if (!wellBaseline || typeof wellBaseline.count !== 'number' || wellBaseline.count < 0) {
    errors.push('سجل الآبار في الحزمة غير صالح.');
  }

  const rockClasses = isRecord(p.rockClasses) ? p.rockClasses : null;
  const rockLayer = layers.find((layer) => layer.key === 'rock-class');
  if (rockLayer) {
    if (!rockClasses) {
      errors.push('طبقة rock-class بلا تربيط أصناف: الرمز بلا اسم لا يُعرض.');
    } else {
      if (rockLayer.classKind !== 'lithological-group') {
        errors.push('طبقة rock-class يجب أن تُعلن أنها مجموعة ليثولوجية لا تكوين.');
      }
      for (const [code, entry] of Object.entries(rockClasses)) {
        if (!isRecord(entry) || typeof entry.nameAr !== 'string' || entry.nameAr === '') {
          errors.push(`تربيط الصنف ${code} بلا اسم عربي.`);
          break;
        }
      }
      const stray = rockLayer.values.find(
        (value) => !Number.isInteger(value) || !Object.prototype.hasOwnProperty.call(rockClasses, String(value)),
      );
      if (stray !== undefined) {
        errors.push(`طبقة rock-class فيها رمز خارج التربيط: ${stray}.`);
      }
    }
  }

  const wells = isRecord(p.wells) ? p.wells : null;
  if (wells) {
    const points = Array.isArray(wells.points) ? wells.points : [];
    if (typeof wells.count !== 'number' || wells.count !== points.length) {
      errors.push('كتلة الآبار بعدد نقاط مخالف لعددها المعلن.');
    }
    const resolvedStatuses = Array.isArray(wells.resolvedStatuses) ? wells.resolvedStatuses : [];
    if (resolvedStatuses.length === 0) {
      errors.push('كتلة الآبار بلا تعريف لما يُعدّ محلولًا.');
    }
    if (typeof wells.gaps !== 'string' || wells.gaps.trim() === '') {
      errors.push('كتلة الآبار بلا سطر فجوات.');
    }
    const fields = Array.isArray(wells.pointFields) ? wells.pointFields : [];
    const expectedFields = ['lat', 'lon', 'wellType', 'status', 'depthClass', 'statusSource'];
    if (fields.join(',') !== expectedFields.join(',')) {
      errors.push('كتلة الآبار بترتيب حقول غير معروف.');
    }
    const tables = isRecord(wells.codeTables) ? wells.codeTables : null;
    const types = tables && Array.isArray(tables.wellTypes) ? tables.wellTypes : [];
    const statuses = tables && Array.isArray(tables.statuses) ? tables.statuses : [];
    const depths = tables && Array.isArray(tables.depthClasses) ? tables.depthClasses : [];
    const sources = tables && Array.isArray(tables.statusSources) ? tables.statusSources : [];
    if (!tables || types.length === 0 || statuses.length === 0 || sources.length === 0) {
      errors.push('كتلة الآبار بلا جداول رموز صالحة.');
    }
    let resolved = 0;
    let duplicates = 0;
    const seen = new Set<string>();
    const statusCounts: Record<string, number> = {};
    const typeCounts: Record<string, number> = {};
    for (const point of points) {
      if (!Array.isArray(point) || point.length !== expectedFields.length) {
        errors.push('كتلة الآبار فيها نقطة لا تطابق ترتيب الحقول المعلن.');
        break;
      }
      const raw = point as number[];
      const lat = Number(raw[0]);
      const lon = Number(raw[1]);
      const typeIndex = Number(raw[2]);
      const statusIndex = Number(raw[3]);
      const depthIndex = Number(raw[4]);
      const sourceIndex = Number(raw[5]);
      const inside =
        typeof bbox?.south === 'number' &&
        typeof bbox?.north === 'number' &&
        typeof bbox?.west === 'number' &&
        typeof bbox?.east === 'number' &&
        lat >= bbox.south && lat <= bbox.north && lon >= bbox.west && lon <= bbox.east;
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || !inside) {
        errors.push(`كتلة الآبار فيها نقطة خارج الحدود: ${lat},${lon}.`);
        break;
      }
      if (
        !Number.isInteger(typeIndex) || typeIndex < 0 || typeIndex >= types.length ||
        !Number.isInteger(statusIndex) || statusIndex < 0 || statusIndex >= statuses.length ||
        !Number.isInteger(depthIndex) || depthIndex < -1 || depthIndex >= depths.length ||
        !Number.isInteger(sourceIndex) || sourceIndex < 0 || sourceIndex >= sources.length
      ) {
        errors.push(`كتلة الآبار فيها رمز خارج جدوله: ${lat},${lon}.`);
        break;
      }
      const key = `${lat},${lon},${typeIndex},${statusIndex},${depthIndex},${sourceIndex}`;
      if (seen.has(key)) duplicates += 1;
      seen.add(key);
      const type = types[typeIndex] as string;
      typeCounts[type] = (typeCounts[type] ?? 0) + 1;
      if (type === 'dug') {
        const status = statuses[statusIndex] as string;
        statusCounts[status] = (statusCounts[status] ?? 0) + 1;
        if (resolvedStatuses.includes(status as never)) resolved += 1;
      }
    }
    if (typeof wells.resolvedCount === 'number' && wells.resolvedCount !== resolved) {
      errors.push('كتلة الآبار: عدد النقاط المحلولة المعلن لا يطابق نقاطها.');
    }
    if (wellBaseline && wells.resolvedCount !== wellBaseline.count) {
      errors.push('سجل الآبار لا يساوي عدد النقاط المحلولة في الكتلة.');
    }
    const declared = isRecord(wells.statusCounts) ? wells.statusCounts : null;
    if (declared) {
      for (const status of statuses) {
        if ((declared[status] ?? 0) !== (statusCounts[status] ?? 0)) {
          errors.push(`كتلة الآبار: عدّ الحالة ${status} لا يطابق نقاطها.`);
          break;
        }
      }
    }
    const declaredTypes = isRecord(wells.typeCounts) ? wells.typeCounts : null;
    if (declaredTypes) {
      for (const type of types) {
        if ((declaredTypes[type] ?? 0) !== (typeCounts[type] ?? 0)) {
          errors.push(`كتلة الآبار: عدّ النوع ${type} لا يطابق نقاطه.`);
          break;
        }
      }
    }
    const byType = isRecord(wells.byType) ? wells.byType : null;
    if (!byType) {
      errors.push('كتلة الآبار بلا تفصيل حسب النوع.');
    } else {
      for (const type of types) {
        const block = byType[type];
        if (!isRecord(block)) continue;
        if (block.count !== (typeCounts[type] ?? 0)) {
          errors.push(`كتلة الآبار: عدّ النوع ${type} لا يطابق نقاطه.`);
          break;
        }
        const bins = isRecord(block.depthBins) ? block.depthBins : {};
        const binTotal = Object.values(bins).reduce<number>((sum, value) => sum + (typeof value === 'number' ? value : 0), 0);
        if (binTotal + (typeof block.depthUnbinned === 'number' ? block.depthUnbinned : 0) !== block.count) {
          errors.push(`كتلة الآبار: تبويبات عمق النوع ${type} لا تجمع إلى عدده.`);
          break;
        }
      }
    }
    void duplicates;
  }

  const score = isRecord(p.score) ? p.score : null;
  if (score) {
    const provenance = isRecord(score.provenance) ? score.provenance : null;
    const coverage = isRecord(score.coverage) ? score.coverage : null;
    const values = isRecord(score.values) ? score.values : null;
    if (score.instrument !== 'refit_logistic' && score.instrument !== 'hand_weighted_index') {
      errors.push('سطح الدرجة بلا أداة قياس معروفة.');
    }
    if (!provenance || !Array.isArray(provenance.factors) || provenance.factors.length === 0) {
      errors.push('سطح الدرجة بلا قائمة عوامل.');
    }
    if (!provenance || !isRecord(provenance.weights)) {
      errors.push('سطح الدرجة بلا أوزان معلنة.');
    }
    const standardisation = provenance && isRecord(provenance.standardisation) ? provenance.standardisation : null;
    if (!standardisation || !isRecord(standardisation.mean) || !isRecord(standardisation.sd)) {
      errors.push('سطح الدرجة بلا تعيير مدخلاته (متوسط وانحراف لكل عامل).');
    }
    if (!values || values.unit !== 'rank-index-0-100' || values.notProbability !== true) {
      errors.push('سطح الدرجة بوحدة قيمة غير معلنة أو يُقرأ كاحتمال.');
    }
    if (!coverage || typeof coverage.missingShare !== 'number') {
      errors.push('سطح الدرجة بلا نسبة خلايا فارغة معلنة.');
    } else if (coverage.missingShare > 0.02) {
      errors.push(`سطح الدرجة ناقص: ${(coverage.missingShare * 100).toFixed(1)}% بلا قيمة.`);
    }
    if (!coverage || typeof coverage.nativeResolutionDeg !== 'number' || coverage.nativeResolutionDeg <= 0) {
      errors.push('سطح الدرجة بلا دقة أصلية معلنة.');
    }
    if (!coverage || typeof coverage.resampling !== 'string' || coverage.resampling === '') {
      errors.push('سطح الدرجة لا يقول كيف أُعيدت معاينته.');
    }
    const cuts = Array.isArray(score.rankCuts) ? score.rankCuts : [];
    if (cuts.length !== 2 || !cuts.every((cut) => typeof cut === 'number')) {
      errors.push('سطح الدرجة بلا قطعتي رتبة معلنتين.');
    }
    if (wells && typeof wells.resolvedCount === 'number' && wells.resolvedCount > 0 && score.instrument && provenance && provenance.kind !== 'six-factor-refit') {
      errors.push('الحزمة تحمل نتيجة آبار وسطحها ليس من الستة عوامل.');
    }
  } else if (wells && typeof wells.resolvedCount === 'number' && wells.resolvedCount > 0) {
    errors.push('الحزمة تحمل نتيجة آبار بلا سطح درجة.');
  }

  const wellsReference = isRecord(p.wellsReference) ? p.wellsReference : null;
  if (wellsReference) {
    const points = Array.isArray(wellsReference.points) ? wellsReference.points : [];
    if (typeof wellsReference.count !== 'number' || wellsReference.count !== points.length) {
      errors.push('طبقة الآبار المرجعية بعدد نقاط مخالف لعددها المعلن.');
    }
    if (wellsReference.notCalibration !== true) {
      errors.push('طبقة الآبار المرجعية يجب أن تُعلن صراحة أنها ليست معايرة.');
    }
  }

  const calibration = isRecord(p.calibration) ? p.calibration : null;
  if (!calibration || typeof calibration.calibrated !== 'boolean') {
    errors.push('حالة المعايرة في الحزمة غير صالحة.');
  }

  if (errors.length > 0) return { ok: false, errors };

  const payload = p as unknown as PackagePayload;
  const expected = checksumOf(payload);
  if (expected !== checksum) {
    return {
      ok: false,
      errors: ['تجزئة الحزمة لا تطابق محتواها: الملف تالف أو عُدّل.'],
    };
  }

  return { ok: true, pkg: { payload, checksum } };
}

export interface FetchProgress {
  readonly receivedBytes: number;
  /** null حين لا يعلن الخادم طول المحتوى (ضغط بلا طول معلن). */
  readonly totalBytes: number | null;
}

/**
 * يقرأ الحزمة ويبلّغ عن التقدّم. الحزمة تُجلب عند أول فتح لا مسبقًا: أول تشغيل
 * يجب أن يفتح بسرعة، والتنزيل يحدث حين يطلب المستخدم الخريطة فعلًا.
 */
export async function fetchPackageWithProgress(
  url: string,
  onProgress?: (progress: FetchProgress) => void,
): Promise<LoadResult> {
  let response: Response;
  try {
    response = await fetch(url);
  } catch {
    return { ok: false, errors: ['تعذر قراءة ملف الحزمة من التطبيق.'] };
  }
  if (!response.ok) {
    return { ok: false, errors: [`ملف الحزمة غير موجود (${response.status}).`] };
  }
  const declared = Number(response.headers.get('content-length') ?? '');
  const totalBytes = Number.isFinite(declared) && declared > 0 ? declared : null;
  let text: string;
  if (response.body && onProgress) {
    const reader = response.body.getReader();
    const chunks: Uint8Array[] = [];
    let received = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value) {
        chunks.push(value);
        received += value.byteLength;
        onProgress({ receivedBytes: received, totalBytes });
      }
    }
    const merged = new Uint8Array(received);
    let offset = 0;
    for (const chunk of chunks) {
      merged.set(chunk, offset);
      offset += chunk.byteLength;
    }
    text = new TextDecoder('utf-8').decode(merged);
  } else {
    text = await response.text();
    onProgress?.({ receivedBytes: text.length, totalBytes });
  }
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return { ok: false, errors: ['ملف الحزمة ليس JSON صالحًا.'] };
  }
  return parsePackage(raw);
}

/** يقرأ الحزمة من رابط ثابت داخل التطبيق (لا شبكة خارجية). */
export async function fetchPackage(url: string): Promise<LoadResult> {
  let response: Response;
  try {
    response = await fetch(url);
  } catch {
    return { ok: false, errors: ['تعذر قراءة ملف الحزمة من التطبيق.'] };
  }
  if (!response.ok) {
    return { ok: false, errors: [`ملف الحزمة غير موجود (${response.status}).`] };
  }
  let raw: unknown;
  try {
    raw = await response.json();
  } catch {
    return { ok: false, errors: ['ملف الحزمة ليس JSON صالحًا.'] };
  }
  return parsePackage(raw);
}
