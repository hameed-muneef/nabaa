/**
 * اختبار حزمة عمران كما تُشحن: لا آبار فيها، ومع ذلك يجب أن تعطي ترتيبًا،
 * بثقة منخفضة، وبتحذير VES صريح، مع بقاء استبعاد «لا تحفر» صارمًا.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { assess } from '../domain/ranking';
import { parsePackage } from './package-loader';
import { valueAt, type RegionPackage } from './package-format';

const RAW = readFileSync(
  new URL('../../public/packages/amran_khamir_kharif_banisuraim.nabaa.json', import.meta.url),
  'utf8',
);

const KHAMIR = { lat: 15.9879, lon: 43.9536 };
// نقطة داخل نطاق العمل المعلن (15.65–16.00)، جنوب خمر.
const KHARIF = { lat: 15.86, lon: 44.03 };

function maskAt(pkg: RegionPackage, lat: number, lon: number): number {
  const { bbox, grid } = pkg.payload;
  const mask = pkg.payload.layers.find((layer) => layer.kind === 'mask');
  if (!mask) return 0;
  const col = Math.floor((lon - bbox.west) / grid.cellSizeDeg);
  const row = Math.floor((bbox.north - lat) / grid.cellSizeDeg);
  return valueAt(mask, grid, { row, col });
}

describe('Amran pilot package', () => {
  const parsed = parsePackage(JSON.parse(RAW));

  it('validates and is not sample data', () => {
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    expect(parsed.pkg.payload.sample).toBe(false);
    expect(parsed.pkg.payload.wellBaseline.count).toBe(0);
  });

  it('refuses north of the package edge and ranks at Khamir inside it', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    // 16.05 شمال حافة البيانات (15.998689) وخارج الحزمة كلها.
    const north = assess({ lat: 16.05, lon: 44.0 }, parsed.pkg, { radiusM: 1500, topN: 5 });
    expect(north.kind).toBe('refused');
    if (north.kind === 'refused') {
      expect(north.code).toBe('outside');
      expect(north.reason).toContain('تغطية');
    }
    // خمير (15.9879) داخل النطاق بعد القرار، فتُحسب له درجة.
    const khamir = assess(KHAMIR, parsed.pkg, { radiusM: 1500, topN: 5 });
    expect(khamir.kind).toBe('ranked');
  });

  it('ranks at Kharif even with no well record', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const result = assess(KHARIF, parsed.pkg, { radiusM: 1500, topN: 5 });
    expect(result.kind).toBe('ranked');
    if (result.kind !== 'ranked') return;
    expect(result.candidates.length).toBeGreaterThan(0);
    expect(result.confidence).toBe('low');
  });

  it('says plainly that the result is uncalibrated and needs a VES check', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const result = assess(KHARIF, parsed.pkg, { radiusM: 1500, topN: 5 });
    if (result.kind !== 'ranked') throw new Error('expected ranked');
    const text = result.gaps.join(' ');
    expect(text).toContain('غير معايرة');
    expect(text).toContain('VES');
  });

  it('never proposes a candidate on a severe no-drill cell', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const result = assess(KHARIF, parsed.pkg, { radiusM: 1500, topN: 5 });
    if (result.kind !== 'ranked') throw new Error('expected ranked');
    for (const candidate of result.candidates) {
      expect(maskAt(parsed.pkg, candidate.lat, candidate.lon)).toBeLessThan(2);
    }
  });
});

describe('USGS 1980 calibration context', () => {
  const parsed = parsePackage(JSON.parse(RAW));

  it('loads the published survey with zero coordinates and keeps it out of any spatial use', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const context = parsed.pkg.payload.calibrationContext;
    expect(context).toBeDefined();
    if (!context) return;
    expect(context.notWellRecords).toBe(true);
    expect(context.records).toBe(context.recordsData.length);
    expect(context.withCoordinates).toBe(0);
    for (const record of context.recordsData) {
      expect(record.lat).toBeNull();
      expect(record.lon).toBeNull();
    }
  });

  it('keeps seasonal dryness separate from outright failure', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const context = parsed.pkg.payload.calibrationContext;
    if (!context) throw new Error('no context');
    const seasonal = context.recordsData.filter((record) => record.outcome === 'seasonalDry');
    expect(seasonal.length).toBeGreaterThan(0);
    for (const record of seasonal) {
      expect(record.note ?? '').toContain('موسميًا');
    }
    expect(context.byOutcome?.seasonalDry).toBe(seasonal.length);
  });

  it('never invents an outcome: ambiguous statuses stay null and flagged', () => {
    if (!parsed.ok) throw new Error(parsed.errors.join('; '));
    const context = parsed.pkg.payload.calibrationContext;
    if (!context) throw new Error('no context');
    const flagged = context.recordsData.filter((record) => record.statusAmbiguous);
    expect(flagged.length).toBe(context.ambiguousHeld);
    for (const record of flagged) {
      expect(record.outcome).toBeNull();
    }
    const allowed = new Set(['success', 'dry', 'seasonalDry', 'abandoned', null]);
    for (const record of context.recordsData) {
      expect(allowed.has(record.outcome)).toBe(true);
    }
  });
});
