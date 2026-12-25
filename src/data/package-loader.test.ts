import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

import { makePackageFile } from './fixtures';
import { checksumOf, parsePackage } from './package-loader';

describe('parsePackage', () => {
  it('accepts a well-formed package', () => {
    const result = parsePackage(makePackageFile());
    expect(result.ok).toBe(true);
  });

  it('rejects a payload whose content no longer matches the checksum', () => {
    const file = makePackageFile();
    const tampered = {
      ...file,
      payload: { ...file.payload, regionNameAr: 'اسم آخر' },
    };
    const result = parsePackage(tampered);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.errors.join(' ')).toContain('تجزئة');
    }
  });

  it('rejects a package with no mask layer', () => {
    const file = makePackageFile();
    const layers = file.payload.layers.filter((layer) => layer.kind !== 'mask');
    const payload = { ...file.payload, layers };
    const result = parsePackage({ payload, checksum: checksumOf(payload) });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('mask');
  });

  it('rejects a layer whose value count does not match the grid', () => {
    const file = makePackageFile();
    const layers = file.payload.layers.map((layer) =>
      layer.key === 'potential' ? { ...layer, values: layer.values.slice(0, 5) } : layer,
    );
    const payload = { ...file.payload, layers };
    const result = parsePackage({ payload, checksum: checksumOf(payload) });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('خلية');
  });

  it('rejects an unsupported schema version', () => {
    const file = makePackageFile();
    const payload = { ...file.payload, schemaVersion: 99 };
    const result = parsePackage({ payload, checksum: checksumOf(payload) });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('99');
  });

  it('rejects something that is not a package at all', () => {
    expect(parsePackage({ hello: 'world' }).ok).toBe(false);
    expect(parsePackage(null).ok).toBe(false);
  });

  it('accepts the demo package that ships in public/packages', () => {
    const raw = readFileSync(join(process.cwd(), 'public/packages/ye-demo-01.nabaa.json'), 'utf8');
    const result = parsePackage(JSON.parse(raw));
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.pkg.payload.sample).toBe(true);
      expect(result.pkg.payload.layers.length).toBeGreaterThan(2);
    }
  });
});
