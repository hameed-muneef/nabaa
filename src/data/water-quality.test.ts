/**
 * ملف الملوحة: القراءة والوسائط وحدود التغطية.
 *
 * الحزمة الحقيقية تُقرأ من الملف، لأن الأخطاء التي نخشاها (وسيط وسائط بدل وسيط
 * القراءات، أو سنة من تاريخ مقروء بالمقلوب) لا تظهر في بيانات مُصنَّعة.
 */
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { loadWaterQuality, salinityNearby, WATER_QUALITY_URL, type WaterQualityFile } from './water-quality';

const FILE = JSON.parse(
  readFileSync(new URL('../../public/data/national-water-quality.nwq.json', import.meta.url), 'utf8'),
) as WaterQualityFile;
const data = loadWaterQuality(FILE);

describe('national water quality file', () => {
  it('carries 42,581 monitored wells and 55,867 EC readings', () => {
    expect(FILE.limits.wellCount).toBe(42_581);
    expect(FILE.limits.readingCount).toBe(55_867);
    expect(data.lon.length).toBe(42_581);
  });

  it('states in the header that medians are pooled, not per-well', () => {
    expect(FILE.choice).toContain('pooled');
  });

  it('carries the 2005 baseline and the recent count in its limits', () => {
    expect(FILE.limits.medianReadingYear).toBe(2005);
    expect(FILE.limits.recentWellCount).toBe(1_314);
  });

  it('returns a pooled median and its median year inside a dense circle', () => {
    const summary = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    expect(summary).not.toBeNull();
    if (!summary) return;
    expect(summary.wells).toBeGreaterThan(5);
    expect(summary.medianEc).toBeGreaterThan(100);
    expect(summary.medianYear).toBeGreaterThan(1990);
    expect(summary.medianYear).toBeLessThanOrEqual(2026);
  });

  it('returns null where the network has no sites, rather than zero', () => {
    // حجة: لا موقع واحد في الشبكة، فالجواب غياب لا صفر.
    expect(salinityNearby(data, { lat: 15.7, lon: 43.6 }, 10_000)).toBeNull();
    // المهرة شرقًا، خارج الشبكة الغربية الوسطى.
    expect(salinityNearby(data, { lat: 16.0, lon: 51.5 }, 25_000)).toBeNull();
  });

  it('agrees with a brute-force pooled median at 12 points', () => {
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
      const ecs: number[] = [];
      const years: number[] = [];
      let wells = 0;
      for (let well = 0; well < data.lon.length; well += 1) {
        const dy = (data.lat[well]! / 1e5 - point.lat) * 111_320;
        const dx = (data.lon[well]! / 1e5 - point.lon) * 111_320 * cosLat;
        if (dx * dx + dy * dy > 8_000 * 8_000) continue;
        wells += 1;
        for (let index = data.offsets[well]!; index < data.offsets[well + 1]!; index += 1) {
          ecs.push(data.ec[index]!);
          years.push(data.year[index]!);
        }
      }
      if (wells === 0) {
        expect(fast).toBeNull();
        continue;
      }
      expect(fast).not.toBeNull();
      if (!fast) continue;
      const sortedEc = [...ecs].sort((a, b) => a - b);
      const sortedYear = [...years].sort((a, b) => a - b);
      const mid = sortedEc.length >> 1;
      const pooled =
        sortedEc.length % 2 === 1 ? sortedEc[mid]! : (sortedEc[mid - 1]! + sortedEc[mid]!) / 2;
      const midYear = sortedYear.length >> 1;
      const yearMedian =
        sortedYear.length % 2 === 1
          ? sortedYear[midYear]!
          : (sortedYear[midYear - 1]! + sortedYear[midYear]!) / 2;
      expect(fast.wells).toBe(wells);
      expect(fast.readings).toBe(ecs.length);
      expect(fast.medianEc).toBe(Math.round(pooled));
      expect(fast.medianYear).toBe(Math.round(yearMedian));
    }
  });

  it('keeps the recent clause off when the recent count is thin', () => {
    const summary = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    if (!summary) return;
    if (summary.recentWells < 10) expect(summary.recentUsable).toBe(false);
    else expect(summary.recentUsable).toBe(true);
  });

  it('fetches a path that exists in the built app, not in the precache', async () => {
    // المسار الذي يطلبه التطبيق يجب أن يقابل ملفًا في public/، وألا يكون في
    // التثبيت المسبق: 941 كيلوبايت في أول تشغيل ثمن لا يدفعه من لا يسأل عن الملوحة.
    const { existsSync } = await import('node:fs');
    const relative = WATER_QUALITY_URL.replace(/^\.?\//, '');
    expect(relative).toBe('data/national-water-quality.nwq.json');
    expect(existsSync(new URL(`../../public/${relative}`, import.meta.url))).toBe(true);

    const { readFileSync } = await import('node:fs');
    const config = readFileSync(new URL('../../vite.config.ts', import.meta.url), 'utf8');
    expect(config).not.toMatch(/globPatterns:[^\n]*data\//);
    expect(config).toMatch(/urlPattern: \/\\\/data\\\/national-water-quality\\\.nwq\\\.json\$\//);
  });
});
