import { useEffect, useState } from 'react';

import { fetchPackage, type LoadResult } from './package-loader';
import type { RegionPackage } from './package-format';

export const DEMO_PACKAGE_URL = '/packages/ye-demo-01.nabaa.json';
/** حزمة حقيقية مبنية من SRTM بخط الإنتاج في pipeline/ — تضاريس فقط. */
export const REAL_PACKAGE_URL = '/packages/ye-highlands-01.nabaa.json';

/**
 * مفتاح التبديل: ?package=real أو VITE_PACKAGE=real يفتح الحزمة الحقيقية،
 * وأي شيء آخر يبقي الحزمة التجريبية. الافتراضي تجريبي، فلا تُعرض بيانات حقيقية بالخطأ.
 */
export function packageUrl(): string {
  const fromQuery =
    typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('package');
  const fromEnv = import.meta.env.VITE_PACKAGE as string | undefined;
  return fromQuery === 'real' || fromEnv === 'real' ? REAL_PACKAGE_URL : DEMO_PACKAGE_URL;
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
