import { describe, expect, it } from 'vitest';

import { parseCoordinate, toWesternDigits } from './arabic-digits';

describe('toWesternDigits', () => {
  it('converts Arabic-Indic digits and the decimal separator', () => {
    expect(toWesternDigits('١٥٫٣٥')).toBe('15.35');
  });

  it('converts extended Arabic-Indic digits', () => {
    expect(toWesternDigits('۴۴')).toBe('44');
  });

  it('leaves Latin digits and signs alone', () => {
    expect(toWesternDigits('-15.35')).toBe('-15.35');
  });
});

describe('parseCoordinate', () => {
  it('parses Arabic-Indic input', () => {
    expect(parseCoordinate('١٥٫٣٥', 90)).toBe(15.35);
  });

  it('rejects text', () => {
    expect(parseCoordinate('abc', 90)).toBeNull();
  });

  it('rejects out-of-range values', () => {
    expect(parseCoordinate('91', 90)).toBeNull();
  });

  it('rejects an empty field', () => {
    expect(parseCoordinate('   ', 90)).toBeNull();
  });
});
