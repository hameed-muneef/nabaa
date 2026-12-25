/**
 * الآبار المعتمدة على الجهاز: تُجلب من الخادم عند وجوده، وتبقى محفوظة للعمل بلا شبكة.
 *
 * لا يدخل هذا المخزن إلا ما اعتمده مشرف. والبلاغات في الانتظار لها مسار آخر (لوحة
 * «آبار معروفة قربك») ولا تُحتسب.
 */

import { apiBase } from './outbox';
import type { ApprovedWell } from '../domain/approved-wells';
import type { StorageLike } from '../lib/storage';

const KEY = 'nabaa.approved-wells.v1';

function defaultStorage(): StorageLike | null {
  if (typeof window === 'undefined' || !window.localStorage) return null;
  return window.localStorage;
}

export function readApprovedWells(storage: StorageLike | null = defaultStorage()): readonly ApprovedWell[] {
  if (!storage) return [];
  try {
    const raw = storage.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    return Array.isArray(parsed) ? (parsed as ApprovedWell[]) : [];
  } catch {
    return [];
  }
}

function writeApprovedWells(wells: readonly ApprovedWell[], storage: StorageLike | null): void {
  if (!storage) return;
  try {
    storage.setItem(KEY, JSON.stringify(wells));
  } catch {
    // التخزين ممتلئ أو محجوب: لا نُسقط شيئًا ولا نُعطّل الواجهة.
  }
}

/**
 * يجلب الآبار المعتمدة ويحفظها. يعيد ما على الجهاز إن تعذّر الوصول، فلا تنكسر الواجهة.
 */
export async function syncApprovedWells(
  base = apiBase(),
  fetchImpl: typeof fetch = fetch,
  storage: StorageLike | null = defaultStorage(),
): Promise<{ readonly wells: readonly ApprovedWell[]; readonly fromServer: boolean }> {
  const cached = readApprovedWells(storage);
  if (!base) return { wells: cached, fromServer: false };
  try {
    const response = await fetchImpl(`${base}/api/v1/wells/approved`);
    if (!response.ok) return { wells: cached, fromServer: false };
    const body = (await response.json()) as { wells?: unknown };
    if (!Array.isArray(body.wells)) return { wells: cached, fromServer: false };
    const wells = body.wells as ApprovedWell[];
    writeApprovedWells(wells, storage);
    return { wells, fromServer: true };
  } catch {
    return { wells: cached, fromServer: false };
  }
}
