/**
 * اختبار الحزمة الحقيقية كما تُشحن: تُقرأ من الملف، تُتحقق تجزئتها،
 * ويجب أن يعطي محرك الترتيب مواقع على تضاريس صنعاء الفعلية.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { assess } from '../domain/ranking';
import { parsePackage } from './package-loader';

const RAW = readFileSync(
  new URL('../../public/packages/ye-highlands-01.nabaa.json', import.meta.url),
  'utf8',
);

describe('real package (SRTM + GLiM)', () => {
  const result = parsePackage(JSON.parse(RAW));

  it('passes the same validation the app applies to any package', () => {
    expect(result.ok).toBe(true);
  });

  it('is not marked as sample data', () => {
    if (!result.ok) throw new Error(result.errors.join('; '));
    expect(result.pkg.payload.sample).toBe(false);
  });

  it('carries a geology layer with a source and a date', () => {
    if (!result.ok) throw new Error(result.errors.join('; '));
    const geology = result.pkg.payload.layers.find((layer) => layer.key === 'geology');
    expect(geology).toBeDefined();
    expect(geology?.source).toContain('GLiM');
    expect(geology?.sourceDate).toBeTruthy();
    expect(geology?.values).toHaveLength(
      result.pkg.payload.grid.width * result.pkg.payload.grid.height,
    );
  });

  it('produces candidates near Sanaa instead of refusing', () => {
    if (!result.ok) throw new Error(result.errors.join('; '));
    const assessment = assess({ lat: 15.35, lon: 44.2 }, result.pkg, { radiusM: 1500, topN: 5 });
    expect(assessment.kind).toBe('ranked');
    if (assessment.kind !== 'ranked') return;
    expect(assessment.candidates.length).toBeGreaterThan(0);
    expect(assessment.candidates[0]?.confidence).toBe('low');
    expect(assessment.candidates[0]?.reasons.length).toBeGreaterThan(0);
    expect(assessment.gaps.join(' ')).toContain('غير معايرة');
  });
});
