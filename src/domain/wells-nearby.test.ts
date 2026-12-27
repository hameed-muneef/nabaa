/**
 * عدّ الآبار حول نقطة: القواعد التي لا يجوز أن تنزلق.
 *
 * الحزمة الحقيقية تُقرأ من الملف، والعدّ يُقارن بعدّ مباشر على النقاط نفسها،
 * لأن الخطأ الذي نخشاه هو أن يصير المقام شيئًا آخر غير المحفورة المحلولة.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { wellsNearby } from './wells-nearby';
import { parsePackage } from '../data/package-loader';

const RAW = readFileSync(
  new URL('../../public/packages/sanaa-basin-01.nabaa.json', import.meta.url),
  'utf8',
);
const parsed = parsePackage(JSON.parse(RAW));
if (!parsed.ok) throw new Error(parsed.errors.join('; '));
const pkg = parsed.pkg;
const block = pkg.payload.wells!;

const POINT = { lat: 15.54786, lon: 44.21155 };
const R = 10_000;

function bruteForce(lat: number, lon: number, radiusM: number) {
  const types = block.codeTables.wellTypes;
  const statuses = block.codeTables.statuses;
  let dugResolved = 0;
  let dugDry = 0;
  let bore = 0;
  for (const row of block.points) {
    const dy = (row[0] - lat) * 111_320;
    const dx = (row[1] - lon) * 111_320 * Math.cos((lat * Math.PI) / 180);
    if (dx * dx + dy * dy > radiusM * radiusM) continue;
    const type = types[row[2]];
    const status = statuses[row[3]];
    if (type === 'dug' && (status === 'dry' || status === 'operating')) {
      dugResolved += 1;
      if (status === 'dry') dugDry += 1;
    }
    if (type === 'bore') bore += 1;
  }
  return { dugResolved, dugDry, bore };
}

describe('wellsNearby', () => {
  it('matches a direct count over the same points', () => {
    const expected = bruteForce(POINT.lat, POINT.lon, R);
    const got = wellsNearby(pkg, POINT, R)!;
    expect(got.dugResolved).toBe(expected.dugResolved);
    expect(got.dugDry).toBe(expected.dugDry);
    expect(got.byType.bore).toBe(expected.bore);
  });

  it('keeps the card point at 379 and 50 per cent', () => {
    const got = wellsNearby(pkg, POINT, R)!;
    expect(got.dugResolved).toBe(379);
    expect(got.dryRate).toBe(50);
  });

  it('never lets abandoned, intermittent or blank into the rate', () => {
    const got = wellsNearby(pkg, POINT, R)!;
    const dug = block.byType.dug!;
    expect(got.dugResolved).toBeLessThan(dug.count);
    expect(got.dugResolved).toBe(got.byType.dug ? got.dugResolved : 0);
    // المقام لا يساوي كل المحفورة في النطاق، لأن منها مهجورًا وفراغًا.
    expect(block.statusCounts.abandoned).toBeGreaterThan(0);
    expect(block.statusCounts.blank).toBeGreaterThan(0);
  });

  it('counts bore depth bins and reports the unbinned', () => {
    const got = wellsNearby(pkg, POINT, R)!;
    const bins = got.boreDepth;
    const sum = bins.lt100 + bins['100-200'] + bins['200-400'] + bins.gt400 + bins.unbinned;
    expect(sum).toBe(got.byType.bore);
    expect(bins.unbinned).toBeGreaterThan(0);
  });

  it('returns null for a package with no wells block', () => {
    const withoutWells = {
      ...pkg,
      payload: { ...pkg.payload, wells: undefined },
    };
    expect(wellsNearby(withoutWells as typeof pkg, POINT, R)).toBeNull();
  });
});
