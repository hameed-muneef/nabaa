import { describe, expect, it } from 'vitest';

import {
  makePackageFile,
  makePayload,
  POINT_CENTER,
  POINT_IN_SEVERE_MASK,
  POINT_NEAR_BEST,
} from '../data/fixtures';
import { parsePackage } from '../data/package-loader';
import type { RegionPackage } from '../data/package-format';
import { assess } from './ranking';

/** حزمة غير مُتحقَّق منها، لاختبار دفاع المحرك حتى لو تخطّت الحزمة المحمّل. */
function unchecked(overrides: Parameters<typeof makePackageFile>[0] = {}): RegionPackage {
  return { payload: makePayload(overrides), checksum: 'unchecked' };
}

function pkgWith(overrides: Parameters<typeof makePackageFile>[0] = {}): RegionPackage {
  const result = parsePackage(makePackageFile(overrides));
  if (!result.ok) throw new Error(`fixture rejected: ${result.errors.join(', ')}`);
  return result.pkg;
}

const withWells = { wellBaseline: { count: 12, source: 'آبار معروفة (اختبار)' } };

describe('assess', () => {
  it('refuses a point outside the package', () => {
    const result = assess({ lat: 16, lon: 45 }, pkgWith(withWells));
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') expect(result.code).toBe('outside');
  });

  it('ranks without a well record, at low confidence, and warns about VES', () => {
    const result = assess(POINT_CENTER, pkgWith());
    expect(result.kind).toBe('ranked');
    if (result.kind !== 'ranked') return;
    expect(result.candidates.length).toBeGreaterThan(0);
    expect(result.confidence).toBe('low');
    expect(result.gaps.join(' ')).toContain('VES');
  });

  it('refuses when the geological layer is missing', () => {
    const base = makePackageFile(withWells);
    const layers = base.payload.layers.filter((layer) => layer.key !== 'geology');
    const result = assess(POINT_CENTER, pkgWith({ ...withWells, layers }));
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') {
      expect(result.code).toBe('no-layer');
      expect(result.reason).toContain('الجيولوجية');
    }
  });

  it('refuses when the priority grid is missing, even if a package slipped past the loader', () => {
    const base = makePackageFile(withWells);
    const layers = base.payload.layers.filter((layer) => layer.kind !== 'potential');
    const result = assess(POINT_CENTER, unchecked({ ...withWells, layers }));
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') expect(result.code).toBe('no-layer');
  });

  it('refuses when the subsidence mask is missing, because no-drill cannot be checked', () => {
    const base = makePackageFile(withWells);
    const layers = base.payload.layers.filter((layer) => layer.kind !== 'mask');
    const result = assess(POINT_CENTER, unchecked({ ...withWells, layers }));
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') {
      expect(result.code).toBe('no-layer');
      expect(result.reason).toContain('لا تحفر');
    }
  });

  it('refuses to assess a point inside a severe subsidence cell', () => {
    const result = assess(POINT_IN_SEVERE_MASK, pkgWith(withWells));
    expect(result.kind).toBe('refused');
    if (result.kind === 'refused') {
      expect(result.code).toBe('no-drill');
      expect(result.reason).toContain('هبوط');
    }
  });

  it('never returns a candidate from a no-drill cell', () => {
    const pkg = pkgWith(withWells);
    const result = assess(POINT_NEAR_BEST, pkg, { radiusM: 2000, topN: 10 });
    expect(result.kind).toBe('ranked');
    if (result.kind !== 'ranked') return;
    expect(result.candidates.length).toBeGreaterThan(0);
    // الخلية (9,9) هي الأعلى قيمة في الشبكة وهي محجوبة، فيجب ألا تظهر.
    for (const candidate of result.candidates) {
      const isMaskedCell =
        Math.abs(candidate.lat - POINT_IN_SEVERE_MASK.lat) < 1e-9 &&
        Math.abs(candidate.lon - POINT_IN_SEVERE_MASK.lon) < 1e-9;
      expect(isMaskedCell).toBe(false);
    }
    expect(result.excludedByMask).toBeGreaterThan(0);
  });

  it('keeps confidence at low while uncalibrated and never reaches high', () => {
    const result = assess(POINT_NEAR_BEST, pkgWith(withWells), { radiusM: 2000 });
    expect(result.kind).toBe('ranked');
    if (result.kind !== 'ranked') return;
    expect(result.confidence).toBe('low');
    for (const candidate of result.candidates) expect(candidate.confidence).toBe('low');
  });

  it('allows medium confidence once calibrated, still never high', () => {
    const result = assess(
      POINT_NEAR_BEST,
      pkgWith({
        ...withWells,
        calibration: { calibrated: true, method: 'آبار معروفة', sampleSize: 210 },
      }),
      { radiusM: 2000 },
    );
    expect(result.kind).toBe('ranked');
    if (result.kind !== 'ranked') return;
    expect(result.confidence).toBe('medium');
    for (const candidate of result.candidates) expect(candidate.confidence).not.toBe('high');
  });

  it('carries reasons and gaps on every candidate', () => {
    const result = assess(POINT_NEAR_BEST, pkgWith(withWells), { radiusM: 2000 });
    if (result.kind !== 'ranked') throw new Error('expected ranked');
    for (const candidate of result.candidates) {
      expect(candidate.reasons.length).toBeGreaterThan(0);
      expect(candidate.gaps.length).toBeGreaterThan(0);
    }
    expect(result.gaps.join(' ')).toContain('تجريبية');
  });

  it('respects the search radius', () => {
    const result = assess(POINT_CENTER, pkgWith(withWells), { radiusM: 400, topN: 10 });
    if (result.kind !== 'ranked') throw new Error('expected ranked');
    for (const candidate of result.candidates) {
      expect(candidate.distanceM).toBeLessThanOrEqual(400);
    }
  });

  it('keeps proposed sites apart and caps the list', () => {
    const result = assess(POINT_CENTER, pkgWith(withWells), {
      radiusM: 2000,
      topN: 3,
      minSeparationM: 700,
    });
    if (result.kind !== 'ranked') throw new Error('expected ranked');
    expect(result.candidates.length).toBeLessThanOrEqual(3);
    for (let i = 0; i < result.candidates.length; i += 1) {
      for (let j = i + 1; j < result.candidates.length; j += 1) {
        const a = result.candidates[i];
        const b = result.candidates[j];
        if (!a || !b) continue;
        const dLat = (a.lat - b.lat) * 111_320;
        const dLon = (a.lon - b.lon) * 111_320 * Math.cos((a.lat * Math.PI) / 180);
        expect(Math.hypot(dLat, dLon)).toBeGreaterThanOrEqual(700);
      }
    }
  });

  it('marks the result as sample data when the package is synthetic', () => {
    const result = assess(POINT_NEAR_BEST, pkgWith(withWells));
    expect(result.sample).toBe(true);
  });
});
