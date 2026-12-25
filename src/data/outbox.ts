/**
 * صندوق الصادر: كل مساهمة تُكتب محليًا أولًا بحالة «في الانتظار»،
 * ولا تُحذف أبدًا. الفشل يبقيها في الانتظار مع سبب ظاهر.
 * الإرسال إلى /api/v1/wells/contribute، وهو يضعها في منطقة الاستقبال فقط.
 */

import type { ValidatedSubmission } from '../domain/well-submission';
import { defaultStorage, readItems, writeItems, type StorageLike } from '../lib/storage';

export const OUTBOX_KEY = 'nabaa.outbox';
export const OUTBOX_VERSION = 1;

export type OutboxState = 'queued' | 'sent' | 'rejected';

export interface OutboxEntry {
  readonly id: string;
  readonly createdAt: string;
  readonly submission: ValidatedSubmission;
  readonly state: OutboxState;
  readonly attempts: number;
  readonly lastAttemptAt: string | null;
  readonly lastError: string | null;
  readonly remoteId: number | null;
}

export interface Outbox {
  list(): OutboxEntry[];
  enqueue(submission: ValidatedSubmission, now?: string): OutboxEntry;
  markSent(id: string, remoteId: number | null, now?: string): void;
  markFailed(id: string, reason: string, now?: string): void;
  markRejected(id: string, reason: string, now?: string): void;
  pending(): OutboxEntry[];
}

export function apiBase(): string {
  const configured = (import.meta.env.VITE_API_BASE as string | undefined) ?? '';
  return configured.replace(/\/$/, '');
}

export function createOutbox(storage: StorageLike = defaultStorage()): Outbox {
  const read = () => readItems<OutboxEntry>(storage, OUTBOX_KEY, OUTBOX_VERSION);
  const write = (items: readonly OutboxEntry[]) => writeItems(storage, OUTBOX_KEY, OUTBOX_VERSION, items);

  return {
    list: () => read(),
    pending: () => read().filter((entry) => entry.state === 'queued'),
    enqueue(submission, now = new Date().toISOString()) {
      const items = read();
      const entry: OutboxEntry = {
        id: `w-${now}-${items.length + 1}`,
        createdAt: now,
        submission,
        state: 'queued',
        attempts: 0,
        lastAttemptAt: null,
        lastError: null,
        remoteId: null,
      };
      write([...items, entry]);
      return entry;
    },
    markSent(id, remoteId, now = new Date().toISOString()) {
      write(
        read().map((entry) =>
          entry.id === id
            ? { ...entry, state: 'sent', remoteId, lastAttemptAt: now, lastError: null, attempts: entry.attempts + 1 }
            : entry,
        ),
      );
    },
    markFailed(id, reason, now = new Date().toISOString()) {
      // يبقى في الانتظار: لا يُسقط شيء، والسبب يظهر للمستخدم.
      write(
        read().map((entry) =>
          entry.id === id
            ? { ...entry, state: 'queued', lastAttemptAt: now, lastError: reason, attempts: entry.attempts + 1 }
            : entry,
        ),
      );
    },
    markRejected(id, reason, now = new Date().toISOString()) {
      write(
        read().map((entry) =>
          entry.id === id
            ? { ...entry, state: 'rejected', lastAttemptAt: now, lastError: reason, attempts: entry.attempts + 1 }
            : entry,
        ),
      );
    },
  };
}

export interface FlushResult {
  readonly sent: number;
  readonly failed: number;
  readonly skipped: boolean;
}

/** يحاول إرسال كل ما في الانتظار. بلا شبكة يعيد skipped بلا تغيير أي حالة. */
export async function flushOutbox(
  outbox: Outbox,
  fetchImpl: typeof fetch = fetch,
  base = apiBase(),
): Promise<FlushResult> {
  const pending = outbox.pending();
  if (pending.length === 0) return { sent: 0, failed: 0, skipped: false };
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return { sent: 0, failed: 0, skipped: true };
  }

  let sent = 0;
  let failed = 0;
  for (const entry of pending) {
    const { submission } = entry;
    try {
      const response = await fetchImpl(`${base}/api/v1/wells/contribute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lat: submission.lat,
          lon: submission.lon,
          claimed_outcome: submission.outcome,
          depth_m: submission.depthM,
          static_level_m: submission.waterDepthM,
          drilled_on: submission.drilledOn,
          notes: submission.note,
          contributor_ref: submission.contributorRef,
          coordinate_type: submission.coordinateType ?? 'unknown',
        }),
      });
      if (response.ok) {
        const body = (await response.json().catch(() => ({}))) as { id?: number };
        outbox.markSent(entry.id, body.id ?? null);
        sent += 1;
      } else if (response.status >= 400 && response.status < 500) {
        const detail = await response
          .json()
          .then((body: { detail?: string }) => body.detail ?? `HTTP ${response.status}`)
          .catch(() => `HTTP ${response.status}`);
        outbox.markRejected(entry.id, detail);
        failed += 1;
      } else {
        outbox.markFailed(entry.id, `الخادم لم يستقبل الآن (${response.status}). سيبقى في الانتظار.`);
        failed += 1;
      }
    } catch (error) {
      outbox.markFailed(entry.id, `تعذر الوصول إلى الخادم: ${(error as Error).message}`);
      failed += 1;
    }
  }
  return { sent, failed, skipped: false };
}
