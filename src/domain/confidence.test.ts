import { describe, expect, it } from 'vitest';

import { evaluateSite } from './confidence';

const present = { geology: 'available', wells: 'available', grid: 'available' } as const;

describe('evaluateSite', () => {
  it('refuses to score without a digital geological map', () => {
    const result = evaluateSite({
      layers: { ...present, geology: 'missing' },
      calibrated: true,
      rawScore: 72,
    });
    expect(result.kind).toBe('refused');
  });

  it('scores without a well record, stays at low confidence, and warns that VES is required', () => {
    const result = evaluateSite({
      layers: { ...present, wells: 'missing' },
      calibrated: false,
      rawScore: 72,
    });
    expect(result.kind).toBe('scored');
    if (result.kind !== 'scored') return;
    expect(result.confidence).toBe('low');
    expect(result.reasons.join(' ')).toContain('VES');
    expect(result.reasons.join(' ')).toContain('لا سجل آبار');
  });

  it('refuses to score when the priority grid is not shipped', () => {
    const result = evaluateSite({
      layers: { ...present, grid: 'missing' },
      calibrated: true,
      rawScore: 72,
    });
    expect(result.kind).toBe('refused');
  });

  it('caps an uncalibrated model at low confidence', () => {
    const result = evaluateSite({ layers: present, calibrated: false, rawScore: 88 });
    expect(result).toMatchObject({ kind: 'scored', confidence: 'low', score: 88 });
  });

  it('never returns high confidence in phase 0', () => {
    const result = evaluateSite({ layers: present, calibrated: true, rawScore: 99 });
    expect(result.kind).toBe('scored');
    if (result.kind === 'scored') {
      expect(result.confidence).toBe('medium');
      expect(result.confidence).not.toBe('high');
    }
  });

  it('always explains itself', () => {
    const result = evaluateSite({ layers: present, calibrated: false, rawScore: 40 });
    if (result.kind !== 'scored') throw new Error('expected a scored result');
    expect(result.reasons.length).toBeGreaterThan(0);
  });

  it('clamps the raw score into 0..100', () => {
    const low = evaluateSite({ layers: present, calibrated: true, rawScore: -12 });
    const high = evaluateSite({ layers: present, calibrated: true, rawScore: 143 });
    if (low.kind !== 'scored' || high.kind !== 'scored') throw new Error('expected scored');
    expect(low.score).toBe(0);
    expect(high.score).toBe(100);
  });
});
