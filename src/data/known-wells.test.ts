import { describe, expect, it } from 'vitest';

import {
  MIN_RECORDS_FOR_STATEMENT,
  REFERENCE_DEPTH_SAFETY_M,
  localDepthFinding,
  referenceDepth,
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
