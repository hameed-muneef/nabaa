/**
 * قرارات المراجعة محفوظة على الجهاز.
 *
 * القاعدة التي بُني عليها: الاعتماد فعل شخص، لا استنتاج تطبيق. فكل قرار يُخزَّن باسم
 * من قرّر ومتى، ومعه القيم السابقة للحقول التي عُدّلت، كي لا يمحو تصحيحٌ لاحق أثرَ ما
 * كان. والرفض ليس حذفًا: السجل يبقى ظاهرًا ويخرج من الأعداد.
 *
 * التخزين محلي أولًا (localStorage) لأن المشرف يعمل في الميدان بلا شبكة، والقرار يجب
 * أن يبقى بعد إعادة التحميل. الإرسال إلى الخادم خطوة تالية، ونجاحها لا يغيّر السجل.
 */

export type ReviewAction = 'approved' | 'rejected';

/** درجة الإثبات عند الاعتماد. «ادعاء» ليست اعتمادًا. */
export type Verification = 'claim' | 'witnessed' | 'documented';

export interface FieldCorrection {
  readonly field: string;
  readonly from: string | null;
  readonly to: string | null;
}

export interface ReviewDecision {
  readonly contributionId: number;
  readonly action: ReviewAction;
  readonly reviewer: string;
  readonly decidedAt: string;
  readonly verification: Verification;
  readonly corrections: readonly FieldCorrection[];
  readonly note: string | null;
  /** هل وصل القرار إلى الخادم؟ الفشل لا يُسقط القرار. */
  readonly synced: boolean;
}

export interface ReviewStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

const DECISIONS_KEY = 'nabaa.review.decisions.v1';
const PENDING_KEY = 'nabaa.review.pending.v1';
const REVIEWER_KEY = 'nabaa.review.reviewer.v1';

export function browserStorage(): ReviewStorage | null {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

function readJson<T>(storage: ReviewStorage | null, key: string): T | null {
  if (!storage) return null;
  try {
    const raw = storage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function writeJson(storage: ReviewStorage | null, key: string, value: unknown): void {
  if (!storage) return;
  try {
    storage.setItem(key, JSON.stringify(value));
  } catch {
    /* ممتلئ أو محجوب: لا نكسر الشاشة، والقرار يبقى في الذاكرة لهذه الجلسة. */
  }
}

export function loadDecisions(storage: ReviewStorage | null = browserStorage()): ReviewDecision[] {
  const stored = readJson<ReviewDecision[]>(storage, DECISIONS_KEY);
  return Array.isArray(stored) ? stored : [];
}

/** يضيف قرارًا ويُبقي التاريخ كاملًا: القرار السابق لا يُمحى، يُقرأ الأحدث فقط. */
export function saveDecision(
  decision: ReviewDecision,
  storage: ReviewStorage | null = browserStorage(),
): ReviewDecision[] {
  const decisions = [...loadDecisions(storage), decision];
  writeJson(storage, DECISIONS_KEY, decisions);
  return decisions;
}

/** أحدث قرار لكل سجل. */
export function latestByWell(decisions: readonly ReviewDecision[]): Map<number, ReviewDecision> {
  const map = new Map<number, ReviewDecision>();
  for (const decision of decisions) map.set(decision.contributionId, decision);
  return map;
}

export function countByAction(decisions: readonly ReviewDecision[]): { approved: number; rejected: number } {
  let approved = 0;
  let rejected = 0;
  for (const decision of latestByWell(decisions).values()) {
    if (decision.action === 'approved') approved += 1;
    else rejected += 1;
  }
  return { approved, rejected };
}

/** يطبّق تصحيحات القرار على سجل، فيُعرض كما اعتمده المشرف. */
export function applyCorrections<T extends Record<string, unknown>>(
  record: T,
  decision: ReviewDecision | undefined,
): T {
  if (!decision || decision.corrections.length === 0) return record;
  const next: Record<string, unknown> = { ...record };
  for (const correction of decision.corrections) next[correction.field] = correction.to;
  return next as T;
}

/** الفروق بين ما في السجل وما عدّله المشرف، بالشكل الذي يُحفظ. */
export function diffCorrections(
  before: Record<string, unknown>,
  after: Record<string, unknown>,
  fields: readonly string[],
): FieldCorrection[] {
  const corrections: FieldCorrection[] = [];
  for (const field of fields) {
    const from = before[field] === undefined || before[field] === null ? null : String(before[field]);
    const to = after[field] === undefined || after[field] === null || after[field] === '' ? null : String(after[field]);
    if (from !== to) corrections.push({ field, from, to });
  }
  return corrections;
}

export interface PendingSnapshot {
  readonly at: string;
  readonly rows: readonly unknown[];
}

export function savePendingSnapshot(
  rows: readonly unknown[],
  storage: ReviewStorage | null = browserStorage(),
  at = new Date().toISOString(),
): void {
  writeJson(storage, PENDING_KEY, { at, rows });
}

export function loadPendingSnapshot(
  storage: ReviewStorage | null = browserStorage(),
): PendingSnapshot | null {
  const stored = readJson<PendingSnapshot>(storage, PENDING_KEY);
  return stored && Array.isArray(stored.rows) ? stored : null;
}

export function loadReviewer(storage: ReviewStorage | null = browserStorage()): string {
  if (!storage) return '';
  try {
    return storage.getItem(REVIEWER_KEY) ?? '';
  } catch {
    return '';
  }
}

export function saveReviewer(name: string, storage: ReviewStorage | null = browserStorage()): void {
  if (!storage) return;
  try {
    storage.setItem(REVIEWER_KEY, name);
  } catch {
    /* تجاهل */
  }
}
