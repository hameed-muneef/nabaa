/**
 * كل حزمة تُشحن يجب أن يُعطي محركُ الترتيب فيها مرشحين، لا رفضًا.
 *
 * سبب وجود هذا الملف: حزمة صنعاء شُحنت بلا طبقة `geology`، والمحرك يرفض بلاها
 * كل نقطة. مرّ ذلك من كل حراس الخط ومن كل اختبارات المحمّل، لأن أياها لم يسأل
 * السؤال الوحيد الذي يهم: هل يستطيع التطبيق أن يعطي درجة في منطقته الافتراضية؟
 * الحارس هنا يُكتب على المحرك نفسه، لا على مدقق الحزمة، لأن الاثنين اختلفا
 * والمحرك هو من كان على حق.
 */
import { readFileSync, readdirSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { assess } from './ranking';
import { parsePackage } from '../data/package-loader';
import type { RegionPackage } from '../data/package-format';

const DIR = new URL('../../public/packages/', import.meta.url);
const FILES = readdirSync(DIR).filter((name) => name.endsWith('.nabaa.json'));

function load(name: string): RegionPackage {
  const parsed = parsePackage(JSON.parse(readFileSync(new URL(name, DIR), 'utf8')));
  if (!parsed.ok) throw new Error(`${name}: ${parsed.errors.join('; ')}`);
  return parsed.pkg;
}

/** نقاط على شبكة داخل الحدود، متباعدة بما يكفي لتفادي حافة الحزمة. */
function samplePoints(pkg: RegionPackage, steps = 5): { lat: number; lon: number }[] {
  const { bbox } = pkg.payload;
  const points: { lat: number; lon: number }[] = [];
  for (let row = 1; row < steps; row += 1) {
    for (let col = 1; col < steps; col += 1) {
      points.push({
        lat: bbox.south + ((bbox.north - bbox.south) * row) / steps,
        lon: bbox.west + ((bbox.east - bbox.west) * col) / steps,
      });
    }
  }
  return points;
}

describe.each(FILES)('%s', (name) => {
  const pkg = load(name);

  it('never refuses for missing data, and does grade somewhere', () => {
    const points = samplePoints(pkg);
    const results = points.map((point) => ({
      point,
      result: assess(point, pkg, { radiusM: 1500, topN: 5 }),
    }));
    // الرفض بسبب «لا تحفر هنا» سلوك صحيح: الطبقة تقول ذلك. الرفض بسبب طبقة
    // ناقصة عيب: الحزمة لا تستطيع أن تعطي درجة في منطقتها.
    const missingData = results.filter(
      ({ result }) => result.kind === 'refused' && result.code === 'no-layer',
    );
    expect(
      missingData.map(({ point, result }) =>
        result.kind === 'refused'
          ? `${point.lat.toFixed(4)},${point.lon.toFixed(4)}: ${result.reason}`
          : '',
      ),
    ).toEqual([]);
    const graded = results.filter(({ result }) => result.kind === 'ranked');
    expect(graded.length, `${name}: لا نقطة واحدة حصلت على ترتيب`).toBeGreaterThan(0);
  });

  it('carries every layer the engine needs before it will grade', () => {
    const keys = new Set(pkg.payload.layers.map((layer) => layer.key));
    for (const required of ['potential', 'geology']) {
      expect(keys.has(required), `${name}: طبقة ${required} غائبة`).toBe(true);
    }
    expect(pkg.payload.layers.some((layer) => layer.kind === 'mask')).toBe(true);
  });
});
