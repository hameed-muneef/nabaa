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
  nearestMonitoredWellM,
  salinityNearby,
  WATER_QUALITY_URL,
  type LoadedWaterQuality,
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
  it('carries 42,577 monitored wells and 55,147 EC readings', () => {
    expect(FILE.limits.wellCount).toBe(42_577);
    expect(FILE.limits.readingCount).toBe(55_147);
    expect(data.lon.length).toBe(42_577);
    // كل صفوف الطبقة تُحسب: المشحون + الثابت المسقَط + بلا توصيل.
    expect(
      FILE.limits.readingCount + FILE.dropped.constantWells.readings + FILE.dropped.noEc,
    ).toBe(140_419);
  });

  it('declares the constant wells it dropped instead of letting them weigh', () => {
    const constant = FILE.dropped.constantWells;
    expect(constant.wells).toBe(4);
    expect(constant.readings).toBe(720);
    expect(constant.values).toEqual([1055, 5080, 6000]);
    expect(constant.ids).toContain('TUB_C001');
  });

  it('flags the four governorates the network never entered', () => {
    const flags = FILE.governorates;
    expect(flags.source).toContain('geoBoundaries ADM1');
    expect(flags.items.length).toBe(22);
    const empty = flags.items.filter((item) => !item.hasSites).map((item) => item.name);
    expect(empty.sort()).toEqual(['Al Mahrah Governorate', 'Hajjah Governorate', 'Shabwah Governorate', 'Socotra']);
    const marib = flags.items.find((item) => item.name === "Ma'rib Governorate");
    expect(marib?.hasSites).toBe(true);
    expect(flags.outside).toBe(34);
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
    expect(FILE.limits.recentWellCount).toBe(1_313);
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

  it('gives a distance to the nearest site where the circle is empty', () => {
    // حجة: لا موقع داخل 10 كم، فالاتجاه رقم لا جدار.
    expect(salinityNearby(data, { lat: 15.7, lon: 43.6 }, 10_000)).toBeNull();
    const nearest = nearestMonitoredWellM(data, { lat: 15.7, lon: 43.6 }, 200_000);
    expect(nearest).not.toBeNull();
    if (nearest === null) return;
    expect(nearest).toBeGreaterThan(10_000);
    expect(nearest).toBeLessThanOrEqual(200_000);

    // ويطابق مسحًا كاملًا، وإلا صار الرقم رقم فهرسة لا رقم مسافة.
    for (const point of [
      { lat: 15.7, lon: 43.6 },
      { lat: 14.8, lon: 42.95 },
      { lat: 15.35, lon: 44.2 },
      { lat: 13.58, lon: 44.02 },
      { lat: 17.0, lon: 43.5 },
      { lat: 12.5, lon: 53.9 },
    ]) {
      const cosLat = Math.cos((point.lat * Math.PI) / 180);
      let brute = Number.POSITIVE_INFINITY;
      for (let well = 0; well < data.lon.length; well += 1) {
        const dy = (data.lat[well]! / 1e5 - point.lat) * 111_320;
        const dx = (data.lon[well]! / 1e5 - point.lon) * 111_320 * cosLat;
        brute = Math.min(brute, Math.hypot(dx, dy));
      }
      // سقطرى: 648 كم. البحث لا يتوقّف مبكرًا حين لا يجد قريبًا.
      expect(nearestMonitoredWellM(data, point)).toBe(Math.round(brute));
    }
  });

  it('prints the latest year, not the median year, when a well was re-read', () => {
    // الحالة التي تكلّف: بئر بعشرين قراءة في 2003 وواحدة في 2019. وسيط سنته
    // 2003، وأحدث سنة 2019. البطاقة تطبع السنة التي تصف عمر آخر ما رُصد.
    const synthetic = build({
      wells: [
        {
          lat: 15.0,
          lon: 44.0,
          readings: [
            ...Array.from({ length: 20 }, () => [900, 2003] as [number, number]),
            [1400, 2019] as [number, number],
          ],
        },
        { lat: 15.01, lon: 44.01, readings: [[1000, 2003] as [number, number]] },
      ],
    });
    const summary = salinityNearby(synthetic, { lat: 15.0, lon: 44.0 }, 5_000);
    expect(summary).not.toBeNull();
    if (!summary) return;
    expect(summary.perWellMedianYear).toBe(2003);
    expect(summary.medianLatestYear).toBe(2011);
    expect(summary.recentWells).toBe(1);
    expect(summary.recentUsable).toBe(false);
  });

  it('reports the latest-year median at the three card points', () => {
    const hudaydah = salinityNearby(data, { lat: 14.8, lon: 42.95 }, 10_000);
    const sanaa = salinityNearby(data, { lat: 15.35, lon: 44.2 }, 10_000);
    const marib = salinityNearby(data, { lat: 15.45, lon: 45.33 }, 10_000);
    expect(hudaydah?.medianLatestYear).toBe(2008);
    expect(hudaydah?.perWellMedianYear).toBe(2008);
    expect(sanaa?.medianLatestYear).toBe(2002);
    expect(sanaa?.perWellMedianYear).toBe(2002);
    expect(marib?.medianLatestYear).toBe(2011);
    expect(marib?.perWellMedianYear).toBe(2011);
    expect(marib?.latestYearP10).toBe(2011);
    expect(marib?.latestYearP90).toBe(2011);
    // وفي تايز يفترقان: آبار قليلة أُعيدت قراءتها بعد سنوات.
    const taiz = salinityNearby(data, { lat: 13.58, lon: 44.02 }, 10_000);
    expect(taiz?.medianLatestYear).toBeGreaterThan(taiz?.perWellMedianYear ?? 0);
  });
});

/** ملف مصنوع لاختبار معنى الإحصاء، لا لاختبار الأرقام الوطنية. */
function build(spec: {
  wells: { lat: number; lon: number; readings: [number, number][] }[];
}): LoadedWaterQuality {
  const count = spec.wells.length;
  const lon = new Int32Array(count);
  const lat = new Int32Array(count);
  const counts = new Uint16Array(count);
  const flat: [number, number, number][] = [];
  spec.wells.forEach((well, index) => {
    lon[index] = Math.round(well.lon * 1e5);
    lat[index] = Math.round(well.lat * 1e5);
    counts[index] = well.readings.length;
    for (const [ec, year] of well.readings) flat.push([index, ec, year]);
  });
  const offsets = new Uint32Array(count + 1);
  for (let index = 0; index < count; index += 1) {
    offsets[index + 1] = offsets[index]! + counts[index]!;
  }
  const ec = new Uint16Array(flat.length);
  const year = new Uint16Array(flat.length);
  flat.forEach(([, value, when], position) => {
    ec[position] = value;
    year[position] = when;
  });
  const buckets = new Map<string, number[]>();
  for (let index = 0; index < count; index += 1) {
    const key = `${Math.floor(lat[index]! / 1e5 / 0.05)},${Math.floor(lon[index]! / 1e5 / 0.05)}`;
    const bucket = buckets.get(key);
    if (bucket) bucket.push(index);
    else buckets.set(key, [index]);
  }
  return { meta: FILE, lon, lat, offsets, counts, ec, year, buckets };
}
