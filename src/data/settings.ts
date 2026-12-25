/**
 * الإعدادات: اللغة والوحدات. محلية بالكامل، وتبقى بعد إعادة التحميل.
 * اللغة العربية هي الافتراضية، والإنجليزية تُعلن كحالة «غير مكتملة» لا أكثر.
 */

import { defaultStorage, type StorageLike } from '../lib/storage';

export const SETTINGS_KEY = 'nabaa.settings';

export type Language = 'ar' | 'en';
export type Units = 'metric' | 'local';

export interface Settings {
  readonly language: Language;
  readonly units: Units;
}

const DEFAULTS: Settings = { language: 'ar', units: 'metric' };

export function readSettings(storage: StorageLike = defaultStorage()): Settings {
  const raw = storage.getItem(SETTINGS_KEY);
  if (!raw) return DEFAULTS;
  try {
    const parsed = JSON.parse(raw) as Partial<Settings>;
    return {
      language: parsed.language === 'en' ? 'en' : 'ar',
      units: parsed.units === 'local' ? 'local' : 'metric',
    };
  } catch {
    return DEFAULTS;
  }
}

export function writeSettings(settings: Settings, storage: StorageLike = defaultStorage()): void {
  storage.setItem(SETTINGS_KEY, JSON.stringify(settings));
}

export const LANGUAGE_LABELS: Record<Language, string> = {
  ar: 'العربية',
  en: 'English (غير مكتملة)',
};

export const UNIT_LABELS: Record<Units, string> = {
  metric: 'متري (متر، كم)',
  local: 'محلي (قصبة، ذراع) — غير مطبَّق بعد',
};
