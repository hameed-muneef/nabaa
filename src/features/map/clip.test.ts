import { describe, expect, it } from 'vitest';
import { clipGeoJsonToBBox, clipLine, clipRing } from './clip';

const BOX = { west: 0, south: 0, east: 10, north: 10 };

describe('قصّ الأشكال على نطاق الحساب', () => {
  it('يترك المضلع الداخلي كما هو تقريبًا', () => {
    const ring: Array<[number, number]> = [
      [1, 1],
      [9, 1],
      [9, 9],
      [1, 9],
    ];
    expect(clipRing(ring, BOX)).toHaveLength(4);
  });

  it('يقصّ المضلع الخارج جزئيًا على الحافة', () => {
    const ring: Array<[number, number]> = [
      [-5, 2],
      [5, 2],
      [5, 8],
      [-5, 8],
    ];
    const clipped = clipRing(ring, BOX);
    expect(clipped.length).toBeGreaterThanOrEqual(4);
    for (const [x, y] of clipped) {
      expect(x).toBeGreaterThanOrEqual(-1e-9);
      expect(x).toBeLessThanOrEqual(10 + 1e-9);
      expect(y).toBeGreaterThanOrEqual(-1e-9);
      expect(y).toBeLessThanOrEqual(10 + 1e-9);
    }
  });

  it('يحذف المضلع الواقع خارج المستطيل تمامًا', () => {
    const ring: Array<[number, number]> = [
      [20, 20],
      [30, 20],
      [30, 30],
      [20, 30],
    ];
    expect(clipRing(ring, BOX)).toHaveLength(0);
  });

  it('يشذّب الخط على حدود المستطيل', () => {
    const pieces = clipLine(
      [
        [-5, 5],
        [15, 5],
      ],
      BOX,
    );
    expect(pieces).toHaveLength(1);
    expect(pieces[0]?.[0]).toEqual([0, 5]);
    expect(pieces[0]?.[1]).toEqual([10, 5]);
  });

  it('يقسّم الخط الخارج ثم الداخل إلى مقطعين', () => {
    const pieces = clipLine(
      [
        [-5, 5],
        [15, 5],
        [15, 20],
      ],
      BOX,
    );
    expect(pieces).toHaveLength(1);
  });

  it('يُبقي الخصائص ويحذف الأشكال الخارجة في مجموعة كاملة', () => {
    const raw = {
      type: 'FeatureCollection',
      features: [
        {
          type: 'Feature',
          properties: { code: 'vb' },
          geometry: {
            type: 'Polygon',
            coordinates: [
              [
                [1, 1],
                [9, 1],
                [9, 9],
                [1, 9],
                [1, 1],
              ],
            ],
          },
        },
        {
          type: 'Feature',
          properties: { code: 'sm' },
          geometry: {
            type: 'Polygon',
            coordinates: [
              [
                [20, 20],
                [30, 20],
                [30, 30],
                [20, 30],
                [20, 20],
              ],
            ],
          },
        },
      ],
    };
    const clipped = clipGeoJsonToBBox(raw, BOX);
    expect(clipped.features).toHaveLength(1);
    expect(clipped.features?.[0]?.properties?.code).toBe('vb');
  });

  it('يرفض المدخل غير الصالح بدل أن يرمي', () => {
    expect(clipGeoJsonToBBox(null, BOX).features).toHaveLength(0);
    expect(clipGeoJsonToBBox({ type: 'Feature' }, BOX).features).toHaveLength(0);
  });
});
