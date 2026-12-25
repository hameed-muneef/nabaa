import { useEffect, useState } from 'react';

import { fetchPackage, type LoadResult } from './package-loader';
import type { RegionPackage } from './package-format';

// المسار من قاعدة النشر لا من جذر النطاق: التطبيق قد يُخدَم داخل مجلد فرعي.
const BASE = import.meta.env.BASE_URL;

export const DEMO_PACKAGE_URL = `${BASE}packages/ye-demo-01.nabaa.json`;
/** حزمة حقيقية مبنية من SRTM وGLiM بخط الإنتاج في pipeline/. */
export const REAL_PACKAGE_URL = `${BASE}packages/ye-highlands-01.nabaa.json`;

/** حزمة حوض عمران التجريبي: SRTM وSentinel-2 وSentinel-1 وCHIRPS وGLiM. */
export const AMRAN_PACKAGE_URL = `${BASE}packages/amran_khamir_kharif_banisuraim.nabaa.json`;

const PACKAGES: Record<string, string> = {
  demo: DEMO_PACKAGE_URL,
  real: REAL_PACKAGE_URL,
  amran: AMRAN_PACKAGE_URL,
};

/**
 * مفتاح التبديل: ?package=amran أو ?package=real أو VITE_PACKAGE يفتح حزمة حقيقية،
 * وأي شيء آخر (أو لا شيء) يبقي الحزمة التجريبية، فلا تُعرض بيانات حقيقية بالخطأ.
 */
export function packageUrl(): string {
  const fromQuery =
    typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('package');
  const key = fromQuery ?? (import.meta.env.VITE_PACKAGE as string | undefined) ?? 'demo';
  return PACKAGES[key] ?? DEMO_PACKAGE_URL;
}

export type PackageState =
  | { readonly status: 'loading' }
  | { readonly status: 'error'; readonly errors: readonly string[] }
  | { readonly status: 'ready'; readonly pkg: RegionPackage };

let cached: LoadResult | null = null;

/** يحمّل حزمة المنطقة مرة واحدة ويحتفظ بها، فلا تُقرأ مع كل تنقل. */
export function useDemoPackage(): PackageState {
  const [state, setState] = useState<PackageState>(() =>
    cached
      ? cached.ok
        ? { status: 'ready', pkg: cached.pkg }
        : { status: 'error', errors: cached.errors }
      : { status: 'loading' },
  );

  useEffect(() => {
    if (cached) return;
    let alive = true;
    void fetchPackage(packageUrl()).then((result) => {
      cached = result;
      if (!alive) return;
      setState(
        result.ok
          ? { status: 'ready', pkg: result.pkg }
          : { status: 'error', errors: result.errors },
      );
    });
    return () => {
      alive = false;
    };
  }, []);

  return state;
}
