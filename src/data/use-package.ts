import { useEffect, useState } from 'react';

import { fetchPackageWithProgress, type FetchProgress, type LoadResult } from './package-loader';
import type { RegionPackage } from './package-format';

// المسار من قاعدة النشر لا من جذر النطاق: التطبيق قد يُخدَم داخل مجلد فرعي.
const BASE = import.meta.env.BASE_URL;

export const DEMO_PACKAGE_URL = `${BASE}packages/ye-demo-01.nabaa.json`;
/** حزمة حقيقية مبنية من SRTM وGLiM بخط الإنتاج في pipeline/. */
export const REAL_PACKAGE_URL = `${BASE}packages/ye-highlands-01.nabaa.json`;

/** حزمة حوض صنعاء: سطح النموذج (ستة عوامل) وكتلة الآبار ذات النتيجة. */
export const SANAA_PACKAGE_URL = `${BASE}packages/sanaa-basin-01.nabaa.json`;

/** حزمة حوض عمران التجريبي: SRTM وSentinel-2 وSentinel-1 وCHIRPS وGLiM. */
export const AMRAN_PACKAGE_URL = `${BASE}packages/amran_khamir_kharif_banisuraim.nabaa.json`;

const PACKAGES: Record<string, string> = {
  demo: DEMO_PACKAGE_URL,
  real: REAL_PACKAGE_URL,
  sanaa: SANAA_PACKAGE_URL,
  amran: AMRAN_PACKAGE_URL,
};

/**
 * الحزمة الافتراضية هي حوض صنعاء: هي المنطقة التي فيها نتيجة آبار وسطح من
 * النموذج. تُحفظ مسبقًا وحدها (vite.config.ts)؛ غيرها يُجلب عند فتحه ويُحفظ
 * بالتراكم، فالتشغيل الأول ينزّل منطقة واحدة.
 */
export const DEFAULT_PACKAGE_KEY = 'sanaa';

/**
 * الافتراضي صار الحزمة الحقيقية المبنية من SRTM وGLiM، لأن التطبيق صار يعمل على
 * بيانات حقيقية. الحزمة المُصنَّعة تبقى متاحة للمقارنة والاختبار بـ?package=demo،
 * ولا تُحذف: هي المرجع الذي يُقاس عليه ما تغيّر.
 *
 * ومعرّف منطقة لم يُذكر هنا يُقرأ من packages/<regionId>.nabaa.json مباشرةً، لأن
 * خط الإنتاج يبني مناطق جديدة بأسمائها، والتطبيق يجب أن يفتح ما بناه الخط بلا
 * تعديل في الشيفرة لكل منطقة.
 */
export function packageUrl(): string {
  const fromQuery =
    typeof location === 'undefined' ? null : new URLSearchParams(location.search).get('package');
  const key =
    fromQuery ?? (import.meta.env.VITE_PACKAGE as string | undefined) ?? DEFAULT_PACKAGE_KEY;
  if (PACKAGES[key]) return PACKAGES[key];
  // معرّف منطقة صالح: حروف لاتينية صغيرة وأرقام وشرطة. لا مسارات ولا نقاط.
  if (/^[a-z0-9][a-z0-9_-]{2,63}$/.test(key)) return `${BASE}packages/${key}.nabaa.json`;
  return DEMO_PACKAGE_URL;
}

export type PackageState =
  | {
      readonly status: 'loading';
      readonly receivedBytes: number;
      readonly totalBytes: number | null;
    }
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
      : { status: 'loading', receivedBytes: 0, totalBytes: null },
  );

  useEffect(() => {
    if (cached) return;
    let alive = true;
    void fetchPackageWithProgress(packageUrl(), (progress: FetchProgress) => {
      if (!alive) return;
      setState({
        status: 'loading',
        receivedBytes: progress.receivedBytes,
        totalBytes: progress.totalBytes,
      });
    }).then((result) => {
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
