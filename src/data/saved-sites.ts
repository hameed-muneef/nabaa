/**
 * المواقع المحفوظة وسجل التوصيات: كل نتيجة تحمل الحزمة التي حُسبت منها،
 * فلا تبدو نتيجة قديمة كأنها حالية.
 */

import { defaultStorage, readItems, writeItems, type StorageLike } from '../lib/storage';

export const SITES_KEY = 'nabaa.saved-sites';
export const SITES_VERSION = 1;

export interface SavedSite {
  readonly id: string;
  readonly createdAt: string;
  readonly label: string;
  readonly lat: number;
  readonly lon: number;
  readonly score: number | null;
  readonly confidence: 'low' | 'medium' | 'high' | null;
  readonly regionId: string;
  readonly packageVersion: string;
  readonly packageChecksum: string;
  readonly sample: boolean;
  readonly note: string | null;
}

export interface SavedSites {
  list(): SavedSite[];
  add(site: Omit<SavedSite, 'id' | 'createdAt'>, now?: string): SavedSite;
  remove(id: string): void;
}

export function createSavedSites(storage: StorageLike = defaultStorage()): SavedSites {
  const read = () => readItems<SavedSite>(storage, SITES_KEY, SITES_VERSION);
  const write = (items: readonly SavedSite[]) => writeItems(storage, SITES_KEY, SITES_VERSION, items);

  return {
    list: () => read(),
    add(site, now = new Date().toISOString()) {
      const items = read();
      const entry: SavedSite = { ...site, id: `s-${now}-${items.length + 1}`, createdAt: now };
      write([entry, ...items]);
      return entry;
    },
    remove(id) {
      write(read().filter((entry) => entry.id !== id));
    },
  };
}

/**
 * هل ما زالت نتيجة محفوظة تخص الحزمة المحمّلة الآن؟ المقارنة بالإصدار والتجزئة،
 * لأن الإصدار وحده قد يُعاد بناؤه بمحتوى مختلف.
 */
export function isCurrent(site: SavedSite, regionId: string, packageVersion: string, checksum: string): boolean {
  return site.regionId === regionId && site.packageVersion === packageVersion && site.packageChecksum === checksum;
}
