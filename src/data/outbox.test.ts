/**
 * صندوق الصادر والتحقق: ما لا يجوز أن يُفقد، وما لا يجوز أن يُقبل.
 * كل الاختبارات على مخزن في الذاكرة، فلا تلمس متصفحًا ولا شبكة حقيقية.
 */
import { describe, expect, it, vi } from 'vitest';

import { validateSubmission, type ValidatedSubmission } from '../domain/well-submission';
import { createOutbox, flushOutbox, OUTBOX_KEY } from './outbox';
import type { StorageLike } from '../lib/storage';

function memoryStorage(): StorageLike {
  const map = new Map<string, string>();
  return {
    getItem: (key) => map.get(key) ?? null,
    setItem: (key, value) => void map.set(key, value),
    removeItem: (key) => void map.delete(key),
  };
}

const valid: ValidatedSubmission = {
  outcome: 'success',
  lat: 15.9879,
  lon: 43.9536,
  accuracyM: 8,
  depthM: 120,
  waterDepthM: 60,
  drilledOn: '2024',
  waterLevelDate: null,
  yieldLps: null,
  rockType: null,
  informationSource: null,
  note: 'بئر الجيران',
  contributorRef: null,
};

describe('validateSubmission', () => {
  it('refuses a submission with no outcome', () => {
    const result = validateSubmission({
      outcome: null,
      lat: 15.9,
      lon: 43.9,
      accuracyM: null,
      depthM: null,
      waterDepthM: null,
      waterLevelDate: null,
      yieldLps: null,
      rockType: null,
      informationSource: null,
      drilledOn: null,
      note: '',
      contributorRef: null,
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('حالة البئر');
  });

  it('refuses a submission with no coordinates', () => {
    const result = validateSubmission({
      outcome: 'dry',
      lat: null,
      lon: null,
      accuracyM: null,
      depthM: null,
      waterDepthM: null,
      waterLevelDate: null,
      yieldLps: null,
      rockType: null,
      informationSource: null,
      drilledOn: null,
      note: '',
      contributorRef: null,
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('بلا موقع');
  });

  it('refuses water deeper than the borehole', () => {
    const result = validateSubmission({
      outcome: 'success',
      lat: 15.9,
      lon: 43.9,
      accuracyM: null,
      depthM: 80,
      waterDepthM: 95,
      drilledOn: null,
      waterLevelDate: null,
      yieldLps: null,
      rockType: null,
      informationSource: null,
      note: '',
      contributorRef: null,
    });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors.join(' ')).toContain('منسوب الماء أعمق');
  });

  it('accepts a complete submission and trims the note', () => {
    const result = validateSubmission({
      outcome: 'salty',
      lat: 15.9,
      lon: 43.9,
      accuracyM: 12,
      depthM: 90,
      waterDepthM: 40,
      waterLevelDate: '2023',
      yieldLps: 2.5,
      rockType: 'حجر جيري (مجموعة عمران)',
      informationSource: 'owner',
      drilledOn: '2023-05',
      note: '  مالح  ',
      contributorRef: null,
    });
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.value.note).toBe('مالح');
  });
});

describe('outbox', () => {
  it('survives a reload: a new store on the same storage sees the entry', () => {
    const storage = memoryStorage();
    const first = createOutbox(storage);
    first.enqueue(valid, '2026-12-25T06:00:00.000Z');

    const second = createOutbox(storage);
    expect(second.list()).toHaveLength(1);
    expect(second.list()[0]?.state).toBe('queued');
    expect(storage.getItem(OUTBOX_KEY)).toContain('"version":1');
  });

  it('keeps a failed upload queued with its reason, and loses nothing', async () => {
    const storage = memoryStorage();
    const outbox = createOutbox(storage);
    outbox.enqueue(valid);

    const failing = vi.fn().mockRejectedValue(new Error('network down'));
    const result = await flushOutbox(outbox, failing as unknown as typeof fetch, '');

    expect(result.failed).toBe(1);
    expect(outbox.list()).toHaveLength(1);
    expect(outbox.list()[0]?.state).toBe('queued');
    expect(outbox.list()[0]?.lastError).toContain('تعذر الوصول');
    expect(outbox.pending()).toHaveLength(1);
  });

  it('marks a 4xx as rejected but still keeps the record', async () => {
    const storage = memoryStorage();
    const outbox = createOutbox(storage);
    outbox.enqueue(valid);

    const rejecting = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({ detail: 'نتيجة غير معروفة' }),
    } as unknown as Response);
    await flushOutbox(outbox, rejecting as unknown as typeof fetch, '');

    expect(outbox.list()[0]?.state).toBe('rejected');
    expect(outbox.list()[0]?.lastError).toBe('نتيجة غير معروفة');
    expect(outbox.list()).toHaveLength(1);
  });

  it('marks a 2xx as sent and records the remote id', async () => {
    const storage = memoryStorage();
    const outbox = createOutbox(storage);
    outbox.enqueue(valid);

    const accepting = vi.fn().mockResolvedValue({
      ok: true,
      status: 201,
      json: async () => ({ id: 7, status: 'pending' }),
    } as unknown as Response);
    const result = await flushOutbox(outbox, accepting as unknown as typeof fetch, 'http://api.test');

    expect(result.sent).toBe(1);
    expect(outbox.list()[0]?.state).toBe('sent');
    expect(outbox.list()[0]?.remoteId).toBe(7);
    const call = accepting.mock.calls[0] as unknown as [string, RequestInit];
    expect(call[0]).toBe('http://api.test/api/v1/wells/contribute');
    expect(JSON.parse(String(call[1].body)).claimed_outcome).toBe('success');
  });

  it('does nothing while offline, and leaves everything queued', async () => {
    const storage = memoryStorage();
    const outbox = createOutbox(storage);
    outbox.enqueue(valid);

    const original = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
    Object.defineProperty(globalThis, 'navigator', { value: { onLine: false }, configurable: true });
    const fetchSpy = vi.fn();
    const result = await flushOutbox(outbox, fetchSpy as unknown as typeof fetch, '');
    if (original) Object.defineProperty(globalThis, 'navigator', original);

    expect(result.skipped).toBe(true);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(outbox.pending()).toHaveLength(1);
  });

  it('never reports a queued well as counted: enqueue only ever writes state queued', () => {
    const storage = memoryStorage();
    const outbox = createOutbox(storage);
    outbox.enqueue(valid);
    expect(outbox.list().every((entry) => entry.state === 'queued')).toBe(true);
  });
});
