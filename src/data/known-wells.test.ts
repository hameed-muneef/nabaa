import { beforeEach, describe, expect, it } from 'vitest';

import {
  MIN_RECORDS_FOR_STATEMENT,
  REFERENCE_DEPTH_SAFETY_M,
  loadWellsCache,
  localDepthFinding,
  referenceDepth,
  saveWellsCache,
  type NearbyFieldRecord,
} from './known-wells';
import type { RegionPackage } from './package-format';

function record(id: number, outcome: string, depth: number | null, distance: number): NearbyFieldRecord {
  return {
    id,
    lat: 0,
    lon: 0,
    outcome,
    depth_m: depth,
    drilled_on: null,
    source: 'Fateh',
    coordinate_type: 'read_from_map',
    status: 'pending',
    distance_m: distance,
  };
}

function pkgWith(waterLevels: readonly (number | null)[]): RegionPackage {
  const points = waterLevels.map((waterLevelM, index) => ({
    wellId: `NWRMIS-${index}`,
    district: 'Kharif',
    lat: 15.925,
    lon: 44.007 + index * 0.02,
    waterLevelM,
    ecUScm: null,
  }));
  return {
    checksum: 'x'.repeat(64),
    payload: {
      schemaVersion: 1,
      packageVersion: 'test',
      regionId: 'test',
      regionNameAr: 'اختبار',
      system: 'volcanic-highlands',
      bbox: { west: 43.7, south: 15.65, east: 44.1, north: 16.15 },
      grid: { width: 1, height: 1, cellSizeDeg: 0.0015 },
      layers: [],
      weights: [],
      wellBaseline: { count: 0, source: 'لا يوجد' },
      wellsReference: {
        count: points.length,
        withWaterLevel: points.filter((point) => point.waterLevelM !== null).length,
        recordsOutsideWindow: 0,
        source: 'NWRMIS',
        sourceDate: '2002-2014',
        coordinateType: 'unknown',
        wellStatus: 'unknown',
        gaps: 'كلها آبار أنتجت ماءً.',
        notCalibration: true,
        points,
      },
      calibration: { calibrated: false, sampleSize: 0 },
      subsidence: { sourceAr: '', periodAr: '', maxRateCmPerYear: 0, severeThresholdCmPerYear: 2 },
      permitNotice: { textAr: '', maxUnlicensedDepthM: 60, oneTimeDeepeningM: 20 },
      sample: false,
      builtAt: '2026-12-25T00:00:00Z',
    },
  } as unknown as RegionPackage;
}

describe('جملة السجلات المحلية', () => {
  it('لا تقول شيئًا بأقل من الحد الأدنى', () => {
    const records = [record(1, 'dry', 300, 100), record(2, 'success', 1000, 200)];
    expect(records.length).toBeLessThan(MIN_RECORDS_FOR_STATEMENT);
    expect(localDepthFinding(records)).toBeNull();
  });

  it('تقول الفصل حين يكون الفصل نظيفًا', () => {
    const records = [
      record(1, 'dry', 300, 100),
      record(2, 'dry', 900, 200),
      record(3, 'success', 1000, 300),
      record(4, 'success', 1100, 400),
    ];
    const finding = localDepthFinding(records);
    expect(finding?.kind).toBe('separated');
    if (finding?.kind === 'separated') {
      expect(finding.deepestDry).toBe(900);
      expect(finding.shallowestSuccess).toBe(1000);
      expect(finding.dryCount).toBe(2);
      expect(finding.successCount).toBe(2);
    }
  });

  it('تقول إن السجلات لا تفصل حين لا يكون هناك فصل', () => {
    const records = [
      record(1, 'dry', 600, 100),
      record(2, 'dry', 400, 200),
      record(3, 'success', 500, 300),
    ];
    expect(localDepthFinding(records)?.kind).toBe('mixed');
  });
});

describe('منسوب الطبقة المرجعية ومسافة الأمان', () => {
  it('يعطي رقمًا داخل المسافة الآمنة، مع المسافة', () => {
    const pkg = pkgWith([120]);
    const result = referenceDepth(pkg, { lat: 15.925, lon: 44.007 });
    expect(result.kind).toBe('known');
    if (result.kind === 'known') {
      expect(result.depthM).toBe(120);
      expect(result.distanceM).toBeLessThanOrEqual(REFERENCE_DEPTH_SAFETY_M);
    }
  });

  it('يمتنع خارج المسافة الآمنة ولو وُجد رقم', () => {
    const pkg = pkgWith([120]);
    const far = { lat: 15.925, lon: 44.034072 };
    const result = referenceDepth(pkg, far);
    expect(result.kind).toBe('unknown');
    if (result.kind === 'unknown') {
      expect(result.nearestDistanceM).toBeGreaterThan(REFERENCE_DEPTH_SAFETY_M);
    }
  });

  it('يتجاهل الآبار بلا منسوب', () => {
    const pkg = pkgWith([null, null]);
    expect(referenceDepth(pkg, { lat: 15.925, lon: 44.007 }).kind).toBe('unknown');
  });
});


describe('ذاكرة قائمة الآبار', () => {
  beforeEach(() => {
    const store = new Map<string, string>();
    (globalThis as unknown as { localStorage: Storage }).localStorage = {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => void store.set(key, value),
      removeItem: (key: string) => void store.delete(key),
      clear: () => store.clear(),
      key: () => null,
      length: 0,
    } as Storage;
  });

  it('تحفظ القائمة وتعيدها مع وقتها', () => {
    const rows = [{ id: 1, lat: 15.9, lon: 44.0, outcome: 'dry', depth_m: 300, drilled_on: null, source: null, coordinate_type: 'read_from_map', status: 'verified', distance_m: 120 }];
    saveWellsCache(rows);
    const cached = loadWellsCache();
    expect(cached?.rows).toHaveLength(1);
    expect(cached?.rows[0]?.depth_m).toBe(300);
    expect(typeof cached?.at).toBe('string');
  });

  it('تعيد null بدل أن تخترع قائمة', () => {
    expect(loadWellsCache()).toBeNull();
    localStorage.setItem('nabaa.wells.cache.v1', 'ليس JSON');
    expect(loadWellsCache()).toBeNull();
  });
});
