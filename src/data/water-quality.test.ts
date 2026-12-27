/**
 * ملف الملوحة: القراءة والوسائط وحدود التغطية.
 *
 * الحزمة الحقيقية تُقرأ من الملف، لأن الأخطاء التي نخشاها (وسيط كل القراءات بدل
 * وسيط وسائط الآبار، أو سنة من تاريخ مقروء بالمقلوب) لا تظهر في بيانات مُصنَّعة.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import {
  loadWaterQuality,
  salinityNearby,
  WATER_QUALITY_URL,
  type WaterQualityFile,
} from './water-quality';

const FILE = JSON.parse(
  readFileSync(new URL('../../public/data/national-water-quality.nwq.json', import.meta.url), 'utf8'),
) as WaterQualityFile;
const data = loadWaterQuality(FILE);

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
}

describe('national water quality file', () => {
  it('carries 42,581 monitored wells and 55,867 EC readings', () => {
    expect(FILE.limits.wellCount).toBe(42_581);
    expect(FILE.limits.readingCount).toBe(55_867);
    expect(data.lon.length).toBe(42_581);
  });

  it('names the card statistic and what it is not', () => {
    expect(FILE.statistic).toContain('وسيط وسائط الآبار');
    expect(FILE.statistic).toContain('لا وسيط كل القراءات المجمّعة');
    expect(FILE.choice).toContain('وسيط وسائط الآبار');
  });

  it('names the boundary set, because two sets assign wells differently', () => {
    expect(FILE.notes.boundaries).toContain('geoBoundaries ADM1');
    expect(FILE.notes.boundaries).toContain('OCHA ADM1');
  });

  it('carries the 2005 baseline and the recent count in its limits', () => {
    expect(FILE.limits.medianReadingYear).toBe(2005);
    expect(FILE.limits.recentWellCount).toBe(1_314);
  });

  it('returns a per-well median and its year inside a dense circle', () => {
    const summary = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    expect(summary).not.toBeNull();
    if (!summary) return;
    expect(summary.wells).toBeGreaterThan(5);
    expect(summary.perWellMedianEc).toBeGreaterThan(100);
    expect(summary.perWellMedianYear).toBeGreaterThan(1990);
    expect(summary.perWellMedianYear).toBeLessThanOrEqual(2026);
  });

  it('separates the per-well median from the pooled one where revisits are uneven', () => {
    // عدن: 152 بئرًا و324 قراءة. البئر الذي زُير أكثر لا يجوز أن يوزن أكثر.
    const aden = salinityNearby(data, { lat: 12.85, lon: 45.03 }, 10_000);
    expect(aden).not.toBeNull();
    if (!aden) return;
    expect(aden.pooledMedianEc).toBeGreaterThan(aden.perWellMedianEc);
    expect(aden.pooledMedianEc / aden.perWellMedianEc).toBeGreaterThan(1.2);
    // وحيث الزيارة واحدة لكل بئر يتساوى الإحصاءان: هذا حدّ الأداة لا خطأ فيها.
    const sanaa = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    if (sanaa) expect(sanaa.pooledMedianEc).toBe(sanaa.perWellMedianEc);
  });

  it('returns null where the network has no sites, rather than zero', () => {
    // حجة: لا موقع واحد في الشبكة، فالجواب غياب لا صفر.
    expect(salinityNearby(data, { lat: 15.7, lon: 43.6 }, 10_000)).toBeNull();
    // المهرة شرقًا، خارج الشبكة الغربية الوسطى.
    expect(salinityNearby(data, { lat: 16.0, lon: 51.5 }, 25_000)).toBeNull();
  });

  it('keeps the recent clause off when the recent count is thin', () => {
    const summary = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    if (!summary) return;
    if (summary.recentWells < 10) expect(summary.recentUsable).toBe(false);
    else expect(summary.recentUsable).toBe(true);
  });

  it('agrees with a brute-force per-well median at 12 points', () => {
    // الدلوّية تُقارن بالمسح الكامل، وإلا صار الخطأ خطأ فهرسة لا خطأ إحصاء.
    const points = [
      { lat: 15.35, lon: 44.2 },
      { lat: 14.8, lon: 42.95 },
      { lat: 12.85, lon: 45.03 },
      { lat: 15.95, lon: 48.6 },
      { lat: 15.5, lon: 44.4 },
      { lat: 16.2, lon: 44.7 },
      { lat: 14.2, lon: 43.4 },
      { lat: 13.6, lon: 44.0 },
      { lat: 15.0, lon: 45.5 },
      { lat: 16.9, lon: 43.9 },
      { lat: 14.6, lon: 45.3 },
      { lat: 15.75, lon: 43.95 },
    ];
    for (const point of points) {
      const fast = salinityNearby(data, point, 8_000);
      const cosLat = Math.cos((point.lat * Math.PI) / 180);
      const perWellEc: number[] = [];
      const perWellYear: number[] = [];
      const pooledEc: number[] = [];
      const pooledYear: number[] = [];
      for (let well = 0; well < data.lon.length; well += 1) {
        const dy = (data.lat[well]! / 1e5 - point.lat) * 111_320;
        const dx = (data.lon[well]! / 1e5 - point.lon) * 111_320 * cosLat;
        if (dx * dx + dy * dy > 8_000 * 8_000) continue;
        const ecs: number[] = [];
        const years: number[] = [];
        for (let index = data.offsets[well]!; index < data.offsets[well + 1]!; index += 1) {
          ecs.push(data.ec[index]!);
          years.push(data.year[index]!);
        }
        perWellEc.push(median(ecs));
        perWellYear.push(median(years));
        pooledEc.push(...ecs);
        pooledYear.push(...years);
      }
      if (perWellEc.length === 0) {
        expect(fast).toBeNull();
        continue;
      }
      expect(fast).not.toBeNull();
      if (!fast) continue;
      expect(fast.wells).toBe(perWellEc.length);
      expect(fast.readings).toBe(pooledEc.length);
      expect(fast.perWellMedianEc).toBe(Math.round(median(perWellEc)));
      expect(fast.pooledMedianEc).toBe(Math.round(median(pooledEc)));
      expect(fast.perWellMedianYear).toBe(Math.round(median(perWellYear)));
      expect(fast.pooledMedianYear).toBe(Math.round(median(pooledYear)));
    }
  });

  it('fetches a path that exists in the built app, not in the precache', async () => {
    // المسار الذي يطلبه التطبيق يجب أن يقابل ملفًا في public/، وألا يكون في
    // التثبيت المسبق: 943 كيلوبايت في أول تشغيل ثمن لا يدفعه من لا يسأل عن الملوحة.
    const { existsSync } = await import('node:fs');
    const relative = WATER_QUALITY_URL.replace(/^\.?\//, '');
    expect(relative).toBe('data/national-water-quality.nwq.json');
    expect(existsSync(new URL(`../../public/${relative}`, import.meta.url))).toBe(true);

    const { readFileSync: read } = await import('node:fs');
    const config = read(new URL('../../vite.config.ts', import.meta.url), 'utf8');
    expect(config).not.toMatch(/globPatterns:[^\n]*data\//);
    expect(config).toMatch(/urlPattern: \/\\\/data\\\/national-water-quality\\\.nwq\\\.json\$\//);
  });
});
