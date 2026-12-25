/**
 * تخزين محلي صغير فوق localStorage، بنفس نمط بقية المتاجر: قراءة آمنة،
 * كتابة كاملة، ونسخة في المفتاح نفسه حتى لا يُقرأ شكل قديم كأنه جديد.
 * لا شبكة هنا، ولا يعتمد على React، فيُختبر وحده.
 */

export interface StoredEnvelope<T> {
  readonly version: number;
  readonly items: readonly T[];
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

function memoryStorage(): StorageLike {
  const map = new Map<string, string>();
  return {
    getItem: (key) => map.get(key) ?? null,
    setItem: (key, value) => void map.set(key, value),
    removeItem: (key) => void map.delete(key),
  };
}

/** يعيد localStorage إن وُجد، وإلا مخزنًا في الذاكرة (للاختبار ولبيئات بلا تخزين). */
export function defaultStorage(): StorageLike {
  try {
    if (typeof localStorage !== 'undefined') return localStorage;
  } catch {
    // بعض السياقات ترمي عند مجرد اللمس، فننتقل إلى الذاكرة.
  }
  return memoryStorage();
}

export function readItems<T>(storage: StorageLike, key: string, version: number): T[] {
  const raw = storage.getItem(key);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw) as Partial<StoredEnvelope<T>>;
    if (!parsed || parsed.version !== version || !Array.isArray(parsed.items)) return [];
    return parsed.items as T[];
  } catch {
    return [];
  }
}

export function writeItems<T>(storage: StorageLike, key: string, version: number, items: readonly T[]): void {
  const envelope: StoredEnvelope<T> = { version, items };
  storage.setItem(key, JSON.stringify(envelope));
}
