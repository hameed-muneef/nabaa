/**
 * حالة تنزيل الحزمة عند أول فتح.
 *
 * الحزمة لا تُحفظ مسبقًا: أول تشغيل يفتح بسرعة، والتنزيل يبدأ حين يطلب المستخدم
 * الخريطة. هذا المكوّن يقول ما يجري وكم بقي، لأن شاشة ساكنة على شبكة بطيئة
 * تُقرأ كتعطّل. بعد أول تنزيل تعمل المنطقة بلا شبكة.
 */

import type { PackageState } from '../../data/use-package';
import { ar } from '../../i18n/ar';
import './package-loading.css';

export function PackageLoading({ state }: { state: PackageState }) {
  if (state.status !== 'loading') return null;
  const known = state.totalBytes !== null && state.totalBytes > 0;
  const percent = known
    ? Math.min(100, Math.round((state.receivedBytes / (state.totalBytes as number)) * 100))
    : null;
  const megabytes = (bytes: number) => (bytes / (1024 * 1024)).toFixed(1);

  return (
    <div className="pkg-load" role="status" aria-live="polite">
      <p className="pkg-load__title">
        {percent === null ? ar.packageLoading.title : ar.packageLoading.titlePercent(percent)}
      </p>
      <div
        className={`pkg-load__bar${percent === null ? ' pkg-load__bar--unknown' : ''}`}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        {...(percent === null ? {} : { 'aria-valuenow': percent })}
      >
        <span className="pkg-load__fill" style={percent === null ? {} : { width: `${percent}%` }} />
      </div>
      {state.receivedBytes > 0 ? (
        <p className="pkg-load__meta" dir="ltr">
          {known
            ? `${megabytes(state.receivedBytes)} / ${megabytes(state.totalBytes as number)} MB`
            : `${megabytes(state.receivedBytes)} MB`}
        </p>
      ) : null}
      <p className="pkg-load__note">{ar.packageLoading.note}</p>
    </div>
  );
}
