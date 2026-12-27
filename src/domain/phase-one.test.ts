import { describe, expect, it } from 'vitest';

import { COVERAGE, DECLARED_EXTENT, RAIDA, bearingDegrees, inRaidaDataGap, insideCoverage } from './coverage';
import { parseWellsCsv, wellsToCsv } from './wells-csv';
import { wellsConfidenceFor, type ApprovedWell } from './approved-wells';

describe('نطاق العمل المعلن', () => {
  it('يقبل نقطة داخل النطاق ويرفض ما خارجه', () => {
    expect(insideCoverage({ lat: 15.8, lon: 44.0 })).toBe(true);
    // خمير (15.9879) داخل النطاق بعد رفع الحد الشمالي إلى 16.00.
    expect(insideCoverage({ lat: 15.9879, lon: 43.9536 })).toBe(true);
    // 15.999 داخل الحد المعلن وخارج حواف البيانات: يُرفض، لأن الحكم يحتاج خلية.
    expect(insideCoverage({ lat: 15.999, lon: 44.0 })).toBe(false);
    // شمال 16.00 داخل الحزمة لكن خارج النطاق المعلن.
    expect(insideCoverage({ lat: 16.05, lon: 44.0 })).toBe(false);
    expect(insideCoverage({ lat: 15.4, lon: 44.0 })).toBe(false);
    expect(insideCoverage({ lat: 15.8, lon: 43.5 })).toBe(false);
    // شرق 44.10 داخل الحزمة؟ لا: حد الحزمة الشرقي 44.10 نفسه، فما بعده خارج الاثنين.
    expect(insideCoverage({ lat: 15.8, lon: 44.12 })).toBe(false);
  });

  it('حدود البيانات حواف خلايا كاملة داخل الحد المعلن 15.65–16.00 / 43.75–44.10', () => {
    // حافة آخر صف فعلي، لا الحد المطلوب: الحزمة لا تدّعي أرضًا لا تحملها.
    expect(COVERAGE.south).toBeCloseTo(15.651123596, 8);
    expect(COVERAGE.west).toBeCloseTo(43.75093633, 8);
    expect(COVERAGE.east).toBeCloseTo(44.1, 6);
    expect(COVERAGE.north).toBeCloseTo(15.998689139, 8);
    // البيانات داخل الحد المعلن، ولا تتجاوزه.
    expect(COVERAGE.west).toBeGreaterThan(DECLARED_EXTENT.west);
    expect(COVERAGE.north).toBeLessThan(DECLARED_EXTENT.north);
    expect(COVERAGE.east).toBeLessThanOrEqual(DECLARED_EXTENT.east);
    expect(COVERAGE.south).toBeGreaterThanOrEqual(DECLARED_EXTENT.south);
  });
});

describe('ثغرة البيانات شرق ريدة وشمال شرقها', () => {
  it('الاتجاه من ريدة صحيح', () => {
    expect(bearingDegrees(RAIDA, { lat: RAIDA.lat, lon: RAIDA.lon + 0.05 })).toBeCloseTo(90, 0);
    expect(bearingDegrees(RAIDA, { lat: RAIDA.lat + 0.05, lon: RAIDA.lon })).toBeCloseTo(0, 0);
  });

  it('تقع شرق ريدة وشمال شرقها فقط', () => {
    expect(inRaidaDataGap({ lat: RAIDA.lat + 0.01, lon: RAIDA.lon + 0.03 })).toBe(true);
    expect(inRaidaDataGap({ lat: RAIDA.lat + 0.02, lon: RAIDA.lon + 0.02 })).toBe(true);
    // غربها: لا.
    expect(inRaidaDataGap({ lat: RAIDA.lat + 0.01, lon: RAIDA.lon - 0.03 })).toBe(false);
    // جنوبها: لا.
    expect(inRaidaDataGap({ lat: RAIDA.lat - 0.03, lon: RAIDA.lon + 0.01 })).toBe(false);
  });
});

describe('استيراد CSV والتحقق منه', () => {
  const header =
    'lat,lon,status,depth_m,water_level_m,water_level_date,yield_lps,rock_type,salinity_ec,drilled_on,information_source,accuracy_m,note';

  it('يقبل صفًا صحيحًا ويرفض صفًا بلا إحداثيات أو بحالة مجهولة', () => {
    const text = [
      header,
      '15.9,44.0,منتجة,120,80,2019,3.5,بازلت,,2019,owner,10,بئر الجيران',
      '15.9,44.0,غير معروف,120,,,,,,,,,',
      ',44.0,جافة,90,,,,,,,,,',
    ].join('\n');
    const result = parseWellsCsv(text);
    expect(result.rows).toHaveLength(3);
    expect(result.accepted).toBe(1);
    expect(result.rejected).toBe(2);
    expect(result.rows[0]?.line).toBe(2);
    expect(result.rows[1]?.errors.join(' ')).toContain('حالة البئر');
    expect(result.rows[2]?.errors.join(' ')).toContain('بلا موقع');
  });

  it('يرفض منسوبًا بلا تاريخ قياس، وجافة بمنسوب', () => {
    const text = [
      header,
      '15.9,44.0,منتجة,120,80,,3,,,2019,owner,,',
      '15.9,44.0,جافة,90,40,2019,,,,,,',
    ].join('\n');
    const result = parseWellsCsv(text);
    expect(result.accepted).toBe(0);
    expect(result.rows[0]?.errors.join(' ')).toContain('تاريخ قياسه');
    expect(result.rows[1]?.errors.join(' ')).toContain('جافة لا يكون لها منسوب');
  });

  it('الدورة كاملة: ما يُصدَّر يُقرأ ثانية بنفس القيم', () => {
    const csv = wellsToCsv([
      {
        lat: 15.9,
        lon: 44.0,
        outcome: 'success',
        depthM: 120,
        waterDepthM: 80,
        waterLevelDate: '2019',
        yieldLps: 3.5,
        rockType: 'بازلت',
        drilledOn: '2019',
        note: 'بئر الجيران',
        accuracyM: 10,
        informationSource: 'owner',
      },
    ]);
    const result = parseWellsCsv(csv);
    expect(result.accepted).toBe(1);
    const row = result.rows[0]?.value;
    expect(row?.outcome).toBe('success');
    expect(row?.waterDepthM).toBe(80);
    expect(row?.yieldLps).toBe(3.5);
    expect(row?.note).toBe('بئر الجيران');
  });
});

describe('ثقة الآبار: المسافة والحداثة', () => {
  const now = new Date('2026-12-25T00:00:00Z');
  const well = (lat: number, lon: number, date: string | null): ApprovedWell => ({
    id: 1,
    lat,
    lon,
    outcome: 'success',
    depthM: 1000,
    waterDepthM: null,
    waterLevelDate: date,
    reviewedAt: '2026-12-25',
  });

  it('لا آبار: لا ثقة، والسبب مكتوب', () => {
    const result = wellsConfidenceFor({ lat: 15.9, lon: 44.0 }, [], now);
    expect(result.level).toBe('none');
    expect(result.reason).toContain('لا بئر معتمد');
  });

  it('بئر قريب وقياس حديث: عالية', () => {
    const result = wellsConfidenceFor({ lat: 15.9, lon: 44.0 }, [well(15.901, 44.0, '2024')], now);
    expect(result.level).toBe('high');
  });

  it('بئر بعيد أو قديم: تنزل', () => {
    const far = wellsConfidenceFor({ lat: 15.9, lon: 44.0 }, [well(15.95, 44.0, '2024')], now);
    expect(far.level).toBe('low');
    const stale = wellsConfidenceFor({ lat: 15.9, lon: 44.0 }, [well(15.901, 44.0, '2005')], now);
    expect(stale.level).toBe('low');
  });
});
