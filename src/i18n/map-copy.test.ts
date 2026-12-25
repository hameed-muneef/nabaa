import { describe, expect, it } from 'vitest';
import { LAYER_COPY, MAP_COPY } from './map-copy';

describe('طبقات الخريطة ومجموعاتها', () => {
  it('كل طبقة لها معرّف فريد ومجموعة معروفة', () => {
    const ids = LAYER_COPY.map((layer) => layer.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const layer of LAYER_COPY) {
      expect(Object.keys(MAP_COPY.groups)).toContain(layer.group);
    }
  });

  it('طبقات كل مجموعة متجاورة، فلا تتكرر العناوين في اللوحة', () => {
    const seen: string[] = [];
    for (const layer of LAYER_COPY) {
      if (seen[seen.length - 1] !== layer.group) seen.push(layer.group);
    }
    expect(new Set(seen).size).toBe(seen.length);
  });

  it('المجموعة الأولى هي ما يجيب على السؤال: السطح والآبار والنطاق', () => {
    const answer = LAYER_COPY.filter((layer) => layer.group === 'answer').map((layer) => layer.id);
    expect(answer).toEqual(['surface', 'wells', 'coverage']);
  });

  it('الكثافات معلنة أنها لا تدخل الدرجة', () => {
    for (const layer of LAYER_COPY.filter((entry) => entry.group === 'density')) {
      expect(layer.legend.length).toBeGreaterThan(10);
    }
    expect(MAP_COPY.groups.density).toContain('لا تدخل');
  });
});
