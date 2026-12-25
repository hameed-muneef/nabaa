import { useEffect, useState } from 'react';

import { fetchPackage, type LoadResult } from './package-loader';
import type { RegionPackage } from './package-format';

export const DEMO_PACKAGE_URL = '/packages/ye-demo-01.nabaa.json';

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
    void fetchPackage(DEMO_PACKAGE_URL).then((result) => {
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
