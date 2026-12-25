/**
 * طبقة الهبوط من InSAR: يجب أن تُقرأ كما قيست، وأن يبقى الضجيج خارج القرار.
 * الأرقام هنا من الحزمة المشحونة نفسها، لا من مُصنَّعة.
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

const KHARIF = { lat: 15.85, lon: 44.09 };
const KHAMIR = { lat: 15.9879, lon: 43.9536 };
const BANI_SURAIM = { lat: 16.1253, lon: 43.9602 };

function severityAt(pkg: RegionPackage, lat: number, lon: number): number {
  const { bbox, grid } = pkg.payload;
  const col = Math.floor((lon - bbox.west) / grid.cellSizeDeg);
  const row = Math.floor((bbox.north - lat) / grid.cellSizeDeg);
  let worst = 0;
  for (const layer of pkg.payload.layers) {
    if (layer.kind !== 'mask') continue;
    worst = Math.max(worst, valueAt(layer, grid, { row, col }));
  }
  return worst;
}

describe('subsidence layer (Sentinel-1 InSAR)', () => {
  const parsed = parsePackage(JSON.parse(RAW));
  if (!parsed.ok) throw new Error(parsed.errors.join('; '));
  const pkg = parsed.pkg;

  it('ships as a mask with its source, date and resolution', () => {
    const layer = pkg.payload.layers.find((item) => item.key === 'subsidence');
    expect(layer?.kind).toBe('mask');
    expect(layer?.source).toContain('HyP3');
    expect(layer?.sourceDate).toBe('2026-12-09');
    expect(layer?.values).toHaveLength(pkg.payload.grid.width * pkg.payload.grid.height);
  });

  it('keeps the measured sign convention: positive LOS means subsidence', () => {
    const layer = pkg.payload.layers.find((item) => item.key === 'subsidence');
    expect(layer?.gaps).toContain('موجب');
    expect(pkg.payload.subsidence.sourceAr).toContain('موجب = هبوط');
  });

  it('flags Kharif, where the rate is real', () => {
    expect(severityAt(pkg, KHARIF.lat, KHARIF.lon)).toBeGreaterThanOrEqual(1);
  });

  it('does not flag Khamir or Bani Suraim, where motion is below the noise floor', () => {
    expect(severityAt(pkg, KHAMIR.lat, KHAMIR.lon)).toBe(0);
    expect(severityAt(pkg, BANI_SURAIM.lat, BANI_SURAIM.lon)).toBe(0);
  });

  it('never ranks a cell whose combined mask is severe', () => {
    const result = assess(KHAMIR, pkg, { radiusM: 1500, topN: 5 });
    if (result.kind !== 'ranked') return;
    for (const candidate of result.candidates) {
      expect(severityAt(pkg, candidate.lat, candidate.lon)).toBeLessThan(2);
    }
  });

  it('refuses a point that sits inside a severe cell', () => {
    const { bbox, grid } = pkg.payload;
    const layer = pkg.payload.layers.find((item) => item.key === 'subsidence');
    if (!layer) throw new Error('no subsidence layer');
    // خلية هبوط شديد داخل نطاق العمل المعلن، وإلا رفضها النطاق قبل الحجب.
    const coverage = pkg.payload.coverage ?? bbox;
    let found: { lat: number; lon: number } | null = null;
    layer.values.forEach((value, index) => {
      if (value !== 2 || found) return;
      const row = Math.floor(index / grid.width);
      const col = index % grid.width;
      const cellLat = bbox.north - (row + 0.5) * grid.cellSizeDeg;
      const cellLon = bbox.west + (col + 0.5) * grid.cellSizeDeg;
      if (
        cellLat >= coverage.south && cellLat <= coverage.north &&
        cellLon >= coverage.west && cellLon <= coverage.east
      ) {
        found = { lat: cellLat, lon: cellLon };
      }
    });
    expect(found).not.toBeNull();
    if (!found) return;
    const { lat, lon } = found;
    const result = assess({ lat, lon }, pkg, { radiusM: 500 });
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') expect(result.code).toBe('no-drill');
  });
});
